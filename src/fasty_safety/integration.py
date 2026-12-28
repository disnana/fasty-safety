from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from copy import copy
from itertools import chain, islice
from types import ModuleType
from typing import cast

from fastapi import FastAPI
from fastapi.datastructures import Default
from fastapi.routing import APIRoute
from starlette.types import Lifespan

from ._registry import remember_design
from .audit import AuditError, audit, contract_mismatches, warn
from .design import Auth, Config, Design, Mode, endpoint_specs
from .inspection import shadowing_route


def register(app: FastAPI, design: Design) -> None:
    """Build and validate every route before adding any to the application."""
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    staged = copy(app.router)
    staged.routes = []
    specs = endpoint_specs(design)
    for spec in specs.values():
        endpoint = spec.declaration
        location = f"{spec.method} {spec.path}"
        if spec.auth_conflict or endpoint.auth is Auth.UNDEFINED:
            raise ValueError(f"{location}: declare authentication without weakening inherited requirements")
        if spec.unmapped:
            raise ValueError(
                f"{location}: {', '.join(spec.unmapped)} have no authorization binding. "
                "Bind each declaration to a rejecting dependency."
            )
        if endpoint.auth is Auth.REQUIRED and not spec.dependencies:
            raise ValueError(f"{location}: declare an authentication dependency")
        if endpoint.auth is Auth.PUBLIC and spec.checks:
            raise ValueError(f"{location}: authorization checks require Auth.REQUIRED")
        if "handler" not in vars(endpoint) or not callable(endpoint.handler):
            raise ValueError(f"{location}: bind a handler to {endpoint.__name__}")

        earlier_routes = chain(app.routes, islice(staged.routes, len(staged.routes)))
        staged.add_api_route(
            spec.path, endpoint.handler,
            methods=[spec.method],
            response_model=endpoint.response if endpoint.response is not None else Default(None),
            dependencies=[*spec.dependencies, *spec.checks],
            summary=endpoint.purpose,
            description=endpoint.description,
            status_code=endpoint.status_code,
            deprecated=endpoint.deprecated,
        )
        route = staged.routes[-1]
        if not isinstance(route, APIRoute):
            raise TypeError(f"{location}: the router must create an APIRoute")
        earlier = shadowing_route(earlier_routes, route, spec.method)
        if earlier is not None:
            raise ValueError(f"{location}: conflicts with earlier route {earlier.path}")
        mismatches = tuple(contract_mismatches(route, spec))
        if mismatches:
            raise ValueError(f"{location}: {' '.join(mismatches)}")

    if staged.routes:
        app.router.routes.extend(staged.routes)
        app.openapi_schema = None
        remember_design(app, (spec.declaration for spec in specs.values()))


def protect(
    app: FastAPI, *, design: Design | None = None, config: type[Config] = Config,
) -> None:
    """Run an audit in the application's lifespan before it starts serving requests."""
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    if not isinstance(config.mode, Mode):
        raise TypeError("Config.mode must be a Mode value")
    if config.mode is Mode.OFF:
        return
    original = app.router.lifespan_context
    # A generator supplied as a design must be reusable across lifespan runs.
    if design is not None and not isinstance(design, (type, ModuleType)):
        design = tuple(design)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[Mapping[str, object] | None]:
        async with original(application) as state:
            report = audit(application, design=design, config=config)
            if config.mode is Mode.STRICT and not report.passed:
                raise AuditError(report)
            warn(report)
            yield state

    # The wrapper yields exactly the original lifespan's state, including None.
    app.router.lifespan_context = cast(Lifespan[FastAPI], lifespan)
