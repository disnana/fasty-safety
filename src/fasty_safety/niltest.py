"""Optional CI gate for authorization scenarios executed by NilTest."""

from collections import Counter
from collections.abc import Iterable
from enum import StrEnum

from fastapi import FastAPI
from fastapi.routing import APIRoute
from niltest import RunResult

from ._i18n import Language, LanguageSetting, resolve_language, translate
from .design import Auth, Design, Endpoint, endpoint_specs


class AuthorizationOutcome(StrEnum):
    ANONYMOUS = "anonymous"
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"


def authorization_case_name(endpoint: type[Endpoint], outcome: AuthorizationOutcome) -> str:
    specs = endpoint_specs(endpoint)
    if not specs:
        raise ValueError(f"{endpoint.__name__} must declare an HTTP method and path")
    method, path = next(iter(specs))
    return f"{method} {path} [{outcome}]"


def assert_authorization_coverage(
    app: FastAPI,
    *,
    design: Design,
    result: RunResult,
    required_cases: Iterable[str] = (),
    language: LanguageSetting = Language.AUTO,
) -> None:
    """Fail CI if declarations or their required NilTest results are missing."""
    resolved = resolve_language(language)
    specs = endpoint_specs(design)
    registered = Counter(
        (method, route.path)
        for route in app.routes if isinstance(route, APIRoute)
        for method in route.methods
    )
    problems = [
        translate(resolved, "Missing design: {method} {path}", method=method, path=path)
        for method, path in sorted(registered.keys() - specs.keys())
    ]
    required = set(required_cases)
    for (method, path), spec in specs.items():
        if registered[method, path] != 1:
            problems.append(translate(resolved, "Expected one registered route: {method} {path}", method=method, path=path))
        if spec.auth_conflict or spec.declaration.auth is Auth.UNDEFINED:
            problems.append(translate(resolved, "Unresolved authentication requirement: {method} {path}", method=method, path=path))
        elif spec.declaration.auth is Auth.REQUIRED:
            if not spec.dependencies:
                problems.append(translate(resolved, "Missing declared authentication dependency: {method} {path}", method=method, path=path))
            for outcome in (AuthorizationOutcome.ANONYMOUS, AuthorizationOutcome.ALLOWED):
                required.add(f"{method} {path} [{outcome}]")
            if spec.checks or spec.unmapped:
                required.add(f"{method} {path} [{AuthorizationOutcome.FORBIDDEN}]")

    cases = Counter(case.name for scenario in result.scenarios for case in scenario.cases)
    for name in sorted(required):
        if cases[name] != 1:
            problems.append(translate(resolved, "Expected one executed NilTest case: {name}", name=name))
    if not result.success:
        problems.append(translate(resolved, "NilTest returned failed cases or no executable scenarios"))
    if problems:
        raise AssertionError("\n".join(problems))
