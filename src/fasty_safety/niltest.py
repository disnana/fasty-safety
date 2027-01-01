"""Optional CI gate for authorization scenarios executed by NilTest."""

from collections import Counter
from collections.abc import Iterable

from fastapi import FastAPI
from fastapi.routing import APIRoute
from niltest import RunResult

from ._evidence import EvidenceCondition as EvidenceCondition
from ._evidence import observe_authorization_request as observe_authorization_request
from ._evidence import record_authorization_evidence as record_authorization_evidence
from ._evidence import record_authorization_request as record_authorization_request
from ._evidence import record_authorization_requests as record_authorization_requests
from ._i18n import Language, LanguageSetting, resolve_language, translate
from ._registry import registered_design
from .design import Auth, Design, Endpoint, endpoint_specs
from .design import AuthorizationOutcome as AuthorizationOutcome
from .inspection import effective_routes


def authorization_case_name(endpoint: type[Endpoint], outcome: AuthorizationOutcome) -> str:
    specs = endpoint_specs(endpoint)
    if not specs:
        raise ValueError(f"{endpoint.__name__} must declare an HTTP method and path")
    return next(iter(specs.values())).authorization_case_name(outcome)


def assert_authorization_coverage(
    app: FastAPI,
    *,
    design: Design | None = None,
    result: RunResult,
    required_cases: Iterable[str] = (),
    language: LanguageSetting = Language.AUTO,
) -> None:
    """Fail CI if declarations or their required NilTest results are missing."""
    resolved = resolve_language(language)
    if design is None:
        design = registered_design(app)
    if design is None:
        raise AssertionError(translate(
            resolved, "NilTest requires an explicit design or a design recorded by register()",
        ))
    specs = endpoint_specs(design)
    registered = Counter(
        (method, route.path)
        for route in effective_routes(app) if isinstance(route, APIRoute)
        for method in route.methods or ()
    )
    problems = [
        translate(resolved, "Missing design: {method} {path}", method=method, path=path)
        for method, path in sorted(registered.keys() - specs.keys())
    ]
    required = set(required_cases)
    for (method, path), spec in specs.items():
        required.update(spec.required_authorization_cases())
        if registered[method, path] != 1:
            problems.append(translate(resolved, "Expected one registered route: {method} {path}", method=method, path=path))
        if spec.auth_conflict or spec.declaration.auth is Auth.UNDEFINED:
            problems.append(translate(resolved, "Unresolved authentication requirement: {method} {path}", method=method, path=path))
        elif spec.declaration.auth is Auth.REQUIRED and not spec.dependencies:
            problems.append(translate(resolved, "Missing declared authentication dependency: {method} {path}", method=method, path=path))

    cases = Counter(case.name for scenario in result.scenarios for case in scenario.cases)
    for name in sorted(required):
        if cases[name] != 1:
            problems.append(translate(resolved, "Expected one executed NilTest case: {name}", name=name))
    if not result.success:
        problems.append(translate(resolved, "NilTest returned failed cases or no executable scenarios"))
    if problems:
        raise AssertionError("\n".join(problems))
