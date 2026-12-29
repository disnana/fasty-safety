from enum import Enum
from functools import partial
from html import escape
from typing import Literal, NotRequired, TypedDict

from fastapi.params import Depends

from ._evidence import guard_id
from ._i18n import Language, translate
from .audit import AuditData, AuditReport
from .authorization import _owner_requirement, _permission_requirement, _role_requirement
from .design import Endpoint, EndpointSpec, _as_dependency, _items
from .inspection import ObservedModels, _model_name, _name


class DependencyDeclaration(TypedDict):
    callable: str
    use_cache: bool
    scope: str | None
    security_scopes: list[str]
    required_role: NotRequired[str]
    role_source: NotRequired[str]
    required_permission: NotRequired[str]
    permission_source: NotRequired[str]
    actor_id_source: NotRequired[str]
    owner_id_source: NotRequired[str]


class DependencySource(TypedDict):
    declared_by: str
    inherited: bool
    attribute: str
    dependency: DependencyDeclaration
    guard_id: NotRequired[str]


class AuthorizationDeclaration(TypedDict):
    declared_by: str
    kind: str
    allowed: list[str]
    dependency: DependencyDeclaration | None


class GuardScenario(TypedDict):
    condition: Literal["different_role", "missing_permission", "different_owner", "missing_owner", "missing_actor"]
    requirement: str
    expected: Literal["deny"]


def guard_scenarios(checks: list[DependencyDeclaration]) -> list[GuardScenario]:
    """Change one condition at a time while satisfying the other guards."""
    cases: list[GuardScenario] = []
    for check in checks:
        if "required_role" in check:
            cases.append({"condition": "different_role", "requirement": check["required_role"], "expected": "deny"})
        if "required_permission" in check:
            cases.append({
                "condition": "missing_permission", "requirement": check["required_permission"], "expected": "deny",
            })
        if "owner_id_source" in check:
            source = check["owner_id_source"]
            cases.append({"condition": "different_owner", "requirement": source, "expected": "deny"})
            cases.append({"condition": "missing_owner", "requirement": source, "expected": "deny"})
        if "actor_id_source" in check:
            cases.append({"condition": "missing_actor", "requirement": check["actor_id_source"], "expected": "deny"})
    return cases


class EndpointDeclaration(TypedDict):
    endpoint: str
    method: str
    path: str
    auth: str
    auth_declared_by: str
    auth_conflict: bool
    purpose: str | None
    description: str | None
    request: str | None
    response: str | None
    status_code: int | None
    deprecated: bool | None
    dependencies: list[DependencyDeclaration]
    checks: list[DependencyDeclaration]
    authorization: list[AuthorizationDeclaration]
    unmapped_authorization: tuple[str, ...]
    required_authorization_cases: tuple[str, ...]
    observed_models: NotRequired[list[ObservedModels]]
    suggested_cases: NotRequired[list[GuardScenario]]


class ExportAudit(AuditData):
    structure_passed: bool
    behavior: Literal["not_run"]


class DesignDocument(TypedDict):
    schema_version: int
    source: str
    endpoints: list[EndpointDeclaration]
    audit: NotRequired[ExportAudit]


def _dependency_document(dependency: Depends) -> DependencyDeclaration:
    result: DependencyDeclaration = {
        "callable": _name(dependency.dependency),
        "use_cache": dependency.use_cache,
        "scope": dependency.scope,
        "security_scopes": list(getattr(dependency, "scopes", None) or ()),
    }
    if (requirement := _role_requirement(dependency.dependency)) is not None:
        role = requirement.role
        result["required_role"] = f"{_name(type(role))}.{role.name}" if isinstance(role, Enum) else role
        result["role_source"] = _name(requirement.current_role)
    if (permission_check := _permission_requirement(dependency.dependency)) is not None:
        permission = permission_check.permission
        result["required_permission"] = (
            f"{_name(type(permission))}.{permission.name}" if isinstance(permission, Enum) else permission
        )
        result["permission_source"] = _name(permission_check.current_permissions)
    if (ownership := _owner_requirement(dependency.dependency)) is not None:
        result["actor_id_source"] = _name(ownership.actor_id)
        result["owner_id_source"] = _name(ownership.owner_id)
    return result


def _authorization_document(declaration: type[Endpoint]) -> list[AuthorizationDeclaration]:
    records: list[AuthorizationDeclaration] = []
    for base in reversed(declaration.__mro__):
        if not issubclass(base, Endpoint):
            continue
        binding = vars(base).get("authorization")
        for kind in ("roles", "plans", "permissions"):
            values = _items(vars(base).get(kind, ()), (str, Enum))
            if values:
                guard = getattr(binding, kind, None)
                records.append({
                    "declared_by": _name(base),
                    "kind": kind,
                    "allowed": [
                        f"{_name(type(value))}.{value.name}" if isinstance(value, Enum) else str(value)
                        for value in values
                    ],
                    "dependency": _dependency_document(_as_dependency(guard, kind))
                    if guard is not None else None,
                })
    return records


def dependency_sources(spec: EndpointSpec) -> list[DependencySource]:
    sources: list[DependencySource] = []
    for position, item in enumerate(spec.dependency_sources):
        source: DependencySource = {
            "declared_by": _name(item.declared_by),
            "inherited": item.declared_by is not spec.declaration,
            "attribute": item.attribute,
            "dependency": _dependency_document(item.dependency),
        }
        if position >= len(spec.dependencies):
            source["guard_id"] = guard_id(position - len(spec.dependencies))
        sources.append(source)
    return sources


def endpoint_document(spec: EndpointSpec) -> EndpointDeclaration:
    declaration = spec.declaration
    auth_owner = next(base for base in declaration.__mro__ if "auth" in vars(base))
    checks = [_dependency_document(check) for check in spec.checks]
    return {
        "endpoint": _name(declaration),
        "method": spec.method,
        "path": spec.path,
        "auth": declaration.auth.value,
        "auth_declared_by": _name(auth_owner),
        "auth_conflict": spec.auth_conflict,
        "purpose": declaration.purpose,
        "description": declaration.description,
        "request": _model_name(declaration.request),
        "response": _model_name(declaration.response),
        "status_code": declaration.status_code,
        "deprecated": declaration.deprecated,
        "dependencies": [_dependency_document(dependency) for dependency in spec.dependencies],
        "checks": checks,
        "suggested_cases": guard_scenarios(checks),
        "authorization": _authorization_document(declaration),
        "unmapped_authorization": spec.unmapped,
        "required_authorization_cases": spec.required_authorization_cases(),
    }


def _text(value: str) -> str:
    return escape(value, quote=False).replace("|", "&#124;").replace("\r", "&#13;").replace("\n", "<br>")


def _code(value: str) -> str:
    return f"<code>{_text(value)}</code>"


def _dependency_line(dependency: DependencyDeclaration) -> str:
    options = [f"use_cache={dependency['use_cache']}"]
    if dependency["scope"] is not None:
        options.append(f"scope={dependency['scope']}")
    if dependency["security_scopes"]:
        options.append(f"security_scopes={', '.join(dependency['security_scopes'])}")
    if "required_role" in dependency:
        options.append(f"required_role={dependency['required_role']}")
    if "role_source" in dependency:
        options.append(f"role_source={dependency['role_source']}")
    if "required_permission" in dependency:
        options.append(f"required_permission={dependency['required_permission']}")
    if "permission_source" in dependency:
        options.append(f"permission_source={dependency['permission_source']}")
    if "actor_id_source" in dependency:
        options.append(f"actor_id_source={dependency['actor_id_source']}")
    if "owner_id_source" in dependency:
        options.append(f"owner_id_source={dependency['owner_id_source']}")
    return f"{_code(dependency['callable'])} ({', '.join(_code(option) for option in options)})"


def render_markdown(document: DesignDocument, language: Language, report: AuditReport | None) -> str:
    t = partial(translate, language)
    lines = [
        f"# {t('FastAPI design')}",
        "",
        f"{t('Source')}: {_code(t(document['source']))}",
        "",
        t("This document describes declarations. Check off review items after verifying them."),
        "",
        "| " + " | ".join(t(header) for header in ("Method", "Path", "Authentication", "Purpose")) + " |",
        "| --- | --- | --- | --- |",
    ]
    for item in document["endpoints"]:
        lines.append(
            f"| {_code(item['method'])} | {_code(item['path'])} | "
            f"{_code(t(item['auth']))} | {_text(item['purpose'] or '-')} |"
        )
    for item in document["endpoints"]:
        lines.extend((
            "", f"## {_code(item['method'] + ' ' + item['path'])}", "",
            f"- {t('Endpoint')}: {_code(item['endpoint'])}",
            f"- {t('Authentication declared by')}: {_code(item['auth_declared_by'])}",
        ))
        if item["description"]:
            lines.append(f"- {t('Description')}: {_text(item['description'])}")
        for label, value in (
            ("Request", item["request"]), ("Response", item["response"]),
            ("Status code", item["status_code"]), ("Deprecated", item["deprecated"]),
        ):
            if value is not None:
                lines.append(f"- {t(label)}: {_code(str(value))}")
        for models in item.get("observed_models", []):
            if models["request_models"]:
                lines.append(f"- {t('Observed request models')}: " + ", ".join(
                    _code(model) for model in models["request_models"]
                ))
            if models["response_model"] is not None:
                lines.append(f"- {t('Observed response model')}: {_code(models['response_model'])}")
        for label, dependencies in (
            ("Dependencies", item["dependencies"]), ("Authorization checks", item["checks"]),
        ):
            if dependencies:
                lines.append(f"- {t(label)}")
                lines.extend(f"  - {_dependency_line(dependency)}" for dependency in dependencies)
        for policy in item["authorization"]:
            values = ", ".join(_code(value) for value in policy["allowed"])
            guard = _dependency_line(policy["dependency"]) if policy["dependency"] else t("Unmapped")
            lines.append("- " + t("{kind} from {owner}: {values} ({guard})",
                                  kind=_code(t(policy["kind"])), owner=_code(policy["declared_by"]),
                                  values=values, guard=guard))
        review: list[str] = []
        if item["auth"] == "undefined":
            review.append(t("Decide whether authentication is required."))
        if item["auth"] == "required" and not item["dependencies"]:
            review.append(t("Declare the authentication dependency."))
        if item["auth_conflict"]:
            review.append(t("Resolve the conflict with the inherited authentication requirement."))
        for condition in item["unmapped_authorization"]:
            review.append(t("Bind the {condition} declaration to a rejecting dependency.",
                            condition=_code(t(condition))))
        review.extend(t("Verify {case}", case=_code(case)) for case in item["required_authorization_cases"])
        if review:
            lines.extend(("", f"### {t('Review checklist')}", ""))
            lines.extend(f"- [ ] {task}" for task in review)
        if item.get("suggested_cases"):
            lines.extend(("", f"### {t('Suggested denial tests')}", "",
                          t("Satisfy all other checks and verify denial for each condition."), ""))
            labels = {
                "different_role": "Use a different role from {value}.",
                "missing_permission": "Omit the grant {value}.",
                "different_owner": "Use another owner from {value}.",
                "missing_actor": "Return no authenticated actor ID from {value}.",
                "missing_owner": "Return no owner from {value}.",
            }
            for scenario in item["suggested_cases"]:
                lines.append("- [ ] " + t(labels[scenario["condition"]], value=_code(scenario["requirement"])))
    if report is not None:
        lines.extend(("", f"## {t('Application audit')}", ""))
        lines.append(t("Behavior tests: {status}", status=t("Not run")))
        lines.append("")
        if report.passed:
            lines.append(t("No active findings in the evaluated rules."))
        for finding in report.findings:
            lines.extend((
                f"- [ ] {_code(finding.rule)} {_code(finding.location)}: {_text(finding.message)}",
                f"  - {t('Evidence')} ({t(finding.certainty)}): {_text(finding.evidence)}",
                f"  - {t('Recommendation')}: {_text(finding.recommendation)}",
            ))
    return "\n".join(lines) + "\n"
