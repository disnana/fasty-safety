from collections.abc import Iterable
from dataclasses import asdict, dataclass
from functools import partial
from typing import TextIO, TypedDict, cast
import warnings

from fastapi import FastAPI
from fastapi.routing import APIRoute

from ._i18n import Language, LanguageSetting, resolve_language, translate
from ._registry import registered_design
from .authorization import _owner_requirement, _permission_requirement, _role_requirement
from .design import Auth, Config, Design, EndpointSpec, EndpointSpecs, Ignore, Security, endpoint_specs
from .inspection import (
    broad_cors, dependency_nodes, dependency_scopes, effective_routes, has_host_restriction, is_builtin_route,
    path_parameters, request_models, RouteIndex,
)


class FindingData(TypedDict):
    rule: Security
    message: str
    location: str
    evidence: str
    recommendation: str
    certainty: str
    severity: str


class AuditData(TypedDict):
    passed: bool
    findings: list[FindingData]


@dataclass(frozen=True)
class Finding:
    rule: Security
    message: str
    location: str
    evidence: str
    recommendation: str
    certainty: str = "observed"
    severity: str = "warning"

    def to_dict(self) -> FindingData:
        return cast(FindingData, asdict(self))


@dataclass(frozen=True)
class AuditReport:
    findings: tuple[Finding, ...]
    language: Language = Language.EN

    @property
    def passed(self) -> bool:
        return not self.findings

    def summary(self) -> str:
        if self.passed:
            return translate(self.language, "No active findings in the evaluated rules.")
        evidence = translate(self.language, "Evidence")
        recommendation = translate(self.language, "Recommendation")
        return "\n".join(
            f"[{finding.rule}] {finding.location}: {finding.message}\n"
            f"  {evidence} ({translate(self.language, finding.certainty)}): {finding.evidence}\n"
            f"  {recommendation}: {finding.recommendation}"
            for finding in self.findings
        )

    def show(self, *, file: TextIO | None = None) -> None:
        print(self.summary(), file=file)

    def to_dict(self) -> AuditData:
        return {
            "passed": self.passed,
            "findings": [finding.to_dict() for finding in self.findings],
        }


class SecurityWarning(UserWarning):
    pass


class AuditError(RuntimeError):
    def __init__(self, report: AuditReport) -> None:
        super().__init__(report.summary())
        self.report = report


def _finding(
    language: Language, rule: Security, message: str, location: str,
    evidence: str, recommendation: str, *, certainty: str = "observed", **values: str,
) -> Finding:
    return Finding(
        rule, translate(language, message, **values), location,
        translate(language, evidence, **values), translate(language, recommendation, **values),
        certainty,
    )


def _settings(app: FastAPI, language: Language) -> Iterable[Finding]:
    finding = partial(_finding, language)
    for rule, url, label, option in (
        (Security.DOCS, app.docs_url, "Swagger UI", "docs_url"),
        (Security.REDOC, app.redoc_url, "ReDoc", "redoc_url"),
        (Security.OPENAPI, app.openapi_url, "OpenAPI", "openapi_url"),
    ):
        if url and app.openapi_url:
            yield finding(
                rule, "{label} is enabled.", url,
                "Application configuration. External reachability is unverified.",
                "Set {option}=None if this endpoint is unnecessary.",
                label=label, option=option,
            )
    if app.debug:
        yield finding(Security.DEBUG, "Debug mode is enabled.", "app",
                      "FastAPI debug=True.", "Set debug=False for production.")
    if broad_cors(app):
        yield finding(Security.CORS, "CORS accepts arbitrary origins.", "middleware",
                      "Wildcard origin or unrestricted origin regex in CORSMiddleware.",
                      "Allow only the origins required by the service.")
    if not has_host_restriction(app):
        yield finding(
            Security.TRUSTED_HOST, "No host allowlist was observed.", "middleware",
            "No restrictive TrustedHostMiddleware in app.user_middleware.",
            "Configure an application allowlist or verify equivalent upstream controls.",
            certainty="limited",
        )


def contract_mismatches(
    route: APIRoute, spec: EndpointSpec, language: Language = Language.EN,
) -> Iterable[str]:
    endpoint = spec.declaration
    if endpoint.request is not None and request_models(route) != (endpoint.request,):
        yield translate(language, "Request body model differs from the declared model.")
    if endpoint.response is not None and route.response_model != endpoint.response:
        yield translate(language, "Response model differs from the declared model.")
    if endpoint.status_code is not None and route.status_code != endpoint.status_code:
        yield translate(language, "Status code differs from the declaration.")
    if endpoint.deprecated is not None and bool(route.deprecated) != endpoint.deprecated:
        yield translate(language, "Deprecation setting differs from the declaration.")
    missing_params = route.param_convertors.keys() - set(path_parameters(route))
    if missing_params:
        yield translate(language, "Unbound path parameters: {parameters}",
                        parameters=", ".join(sorted(missing_params)))


def _endpoint_findings(
    app: FastAPI, route: APIRoute, spec: EndpointSpec, location: str, language: Language,
) -> Iterable[Finding]:
    finding = partial(_finding, language)
    if spec.declaration.auth is Auth.UNDEFINED:
        yield _undefined_auth(location, language)
    if spec.auth_conflict or (
        spec.declaration.auth is Auth.PUBLIC and (spec.checks or spec.unmapped)
    ):
        yield finding(
            Security.AUTH_MISMATCH, "Authentication declaration conflicts with constraints.",
            location, "The endpoint declares weaker authentication than inherited or required.",
            "Declare Auth.REQUIRED and review the associated dependencies.",
        )
    if spec.unmapped:
        yield finding(
            Security.UNMAPPED_AUTHORIZATION, "Authorization declarations have no automatic mapping.",
            location, ", ".join(spec.unmapped),
            "Bind each declaration to a rejecting dependency with Authorization.",
        )
    if spec.declaration.auth is Auth.REQUIRED and not spec.dependencies:
        yield finding(
            Security.MISSING_DEPENDENCY, "No authentication dependency was declared.",
            location, "Auth.REQUIRED with empty dependencies.",
            "Declare the dependency that rejects unauthenticated requests.",
        )
    nodes = tuple(dependency_nodes(route.dependant))
    for dependency in (*spec.dependencies, *spec.checks):
        callback = dependency.dependency
        role = _role_requirement(callback)
        owner = _owner_requirement(callback)
        permission = _permission_requirement(callback)
        policy_callbacks = [callback]
        if role is not None:
            policy_callbacks.append(role.current_role)
        if permission is not None:
            policy_callbacks.append(permission.current_permissions)
        if owner is not None:
            policy_callbacks.extend((owner.actor_id, owner.owner_id))
        for policy_callback in policy_callbacks:
            if policy_callback is not None and app.dependency_overrides.get(
                policy_callback, policy_callback,
            ) is not policy_callback:
                name = getattr(policy_callback, "__qualname__", type(policy_callback).__name__)
                yield finding(
                    Security.AUTH_MISMATCH, "A declared dependency is overridden: {name}.", location,
                    "FastAPI dependency_overrides replaces the declared callable.",
                    "Remove the override when validating the declared policy.", name=name,
                )
        scopes = getattr(dependency, "scopes", None) or ()
        if not any(
            node.call is dependency.dependency
            and node.use_cache == dependency.use_cache
            and (dependency.scope is None or node.scope == dependency.scope)
            and set(scopes).issubset(dependency_scopes(node))
            for node in nodes
        ):
            name = getattr(dependency.dependency, "__qualname__", type(dependency.dependency).__name__)
            yield finding(
                Security.MISSING_DEPENDENCY, "Required dependency missing: {name}.", location,
                "No matching callable and dependency options in the registered graph.",
                "Attach the declared dependency with its required options.", name=name,
            )
    for message in contract_mismatches(route, spec, language):
        yield finding(
            Security.CONTRACT_MISMATCH, message, location, "Registered route metadata.",
            "Align the FastAPI route and the endpoint declaration.",
        )


def _undefined_auth(location: str, language: Language) -> Finding:
    return _finding(
        language,
        Security.AUTH_UNDEFINED, "Authentication intent is undefined.", location,
        "No explicit authentication declaration was supplied.",
        "Declare Auth.PUBLIC or Auth.REQUIRED in an Endpoint design.",
    )


def audit(
    app: FastAPI, *, design: Design | None = None, config: type[Config] = Config,
    language: LanguageSetting | None = None,
) -> AuditReport:
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    if design is None:
        design = registered_design(app)
    return _audit_specs(app, endpoint_specs(design) if design is not None else None, config, language)


def _audit_specs(
    app: FastAPI, declarations: EndpointSpecs | None, config: type[Config], language: LanguageSetting | None,
) -> AuditReport:
    resolved = resolve_language(config.language if language is None else language)
    finding = partial(_finding, resolved)
    specs = declarations if declarations is not None else {}
    findings = list(_settings(app, resolved))
    matched = set()
    earlier_routes = RouteIndex()
    for route in effective_routes(app):
        if is_builtin_route(route):
            earlier_routes.add(route)
            continue
        if not isinstance(route, APIRoute) or not route.methods:
            earlier_routes.add(route)
            findings.append(finding(
                Security.UNSUPPORTED_ROUTE, "Route is outside the HTTP API audit.",
                getattr(route, "path", None) or "app", type(route).__name__,
                "Audit the mounted application or route separately.", certainty="limited",
            ))
            continue
        for method in sorted(route.methods):
            key = method, route.path
            location = f"{method} {route.path}"
            if (config.require_response_model and method != "HEAD" and route.response_model is None
                    and (route.status_code or 200) >= 200 and route.status_code not in (204, 205, 304)):
                findings.append(finding(
                    Security.RESPONSE_MODEL, "Missing response model.", location,
                    "FastAPI has no response model for this route.",
                    "Declare a response model or document a scoped exception for a raw response.",
                ))
            earlier = earlier_routes.shadowing_route(route, method)
            if earlier is not None:
                findings.append(finding(
                    Security.AMBIGUOUS_ROUTE, "An earlier route also handles requests for this route.",
                    location, "Earlier registered route: {path}.",
                    "Review route order or use distinct paths.", path=earlier.path,
                ))
            if key in specs:
                matched.add(key)
                endpoint = specs[key].declaration
                if (config.require_public_purpose and endpoint.auth is Auth.PUBLIC
                        and not (isinstance(endpoint.purpose, str) and endpoint.purpose.strip())):
                    findings.append(finding(
                        Security.PUBLIC_PURPOSE, "Missing purpose for public access.", location,
                        "The public endpoint has no stated purpose.",
                        "Explain why this route is public in Endpoint.purpose.",
                    ))
                findings.extend(_endpoint_findings(app, route, specs[key], location, resolved))
            elif declarations is None:
                findings.append(_undefined_auth(location, resolved))
            else:
                findings.append(finding(
                    Security.UNDESIGNED_ROUTE, "Registered route has no design.", location,
                    "No declaration matches the HTTP method and path.",
                    "Add a matching Endpoint declaration.",
                ))
        earlier_routes.add(route)
    for method, path in specs.keys() - matched:
        findings.append(finding(
            Security.MISSING_ROUTE, "Designed route is missing.", f"{method} {path}",
            "No registered FastAPI route matches the HTTP method and path.",
            "Register a matching route or update the design.",
        ))
    ignored = config.ignore
    if isinstance(ignored, (Security, Ignore)):
        ignored = (ignored,)
    rules = set()
    locations = set()
    for entry in ignored:
        if config.strict_ignores and (
            not isinstance(entry, Ignore)
            or not isinstance(entry.reason, str) or not entry.reason.strip()
            or not isinstance(entry.location, str) or not entry.location.strip()
        ):
            raise ValueError(translate(resolved, "Strict ignores require an Ignore with a reason and location."))
        rule = entry.rule if isinstance(entry, Ignore) else entry
        if not isinstance(rule, Security):
            raise TypeError("Config.ignore entries must be Security or Ignore values")
        if isinstance(entry, Ignore) and entry.location is not None:
            locations.add((rule, entry.location))
        else:
            rules.add(rule)
    return AuditReport(tuple(sorted(
        (finding for finding in findings if finding.rule not in rules
         and (finding.rule, finding.location) not in locations),
        key=lambda finding: (finding.location, finding.rule),
    )), language=resolved)


def warn(report: AuditReport) -> None:
    if not report.passed:
        warnings.warn(report.summary(), SecurityWarning, stacklevel=3)
