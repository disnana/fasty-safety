"""FastAPI compatibility adapter for registered routes and dependencies."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
import re
from typing import TypedDict, cast

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.dependencies.utils import get_flat_dependant
from fastapi.routing import APIRoute
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import BaseRoute, Mount, Route


class DependencyData(TypedDict):
    callable: str
    use_cache: bool
    scope: str | None
    security_scopes: tuple[str, ...]
    dependencies: tuple["DependencyData", ...]


class RouteData(TypedDict):
    order: int
    kind: str
    path: str | None
    methods: tuple[str, ...]
    handler: str | None
    path_parameters: tuple[str, ...]
    dependencies: tuple[DependencyData, ...]
    request_models: tuple[str, ...]
    response_model: str | None
    status_code: int | None
    deprecated: bool
    include_in_schema: bool | None


class AppData(TypedDict):
    routes: tuple[RouteData, ...]
    middleware: tuple[str, ...]
    docs_url: str | None
    redoc_url: str | None
    openapi_url: str | None
    debug: bool


@dataclass(frozen=True)
class DependencyInfo:
    callable: str
    use_cache: bool
    scope: str | None
    security_scopes: tuple[str, ...]
    dependencies: tuple["DependencyInfo", ...]


@dataclass(frozen=True)
class RouteInfo:
    order: int
    kind: str
    path: str | None
    methods: tuple[str, ...]
    handler: str | None
    path_parameters: tuple[str, ...]
    dependencies: tuple[DependencyInfo, ...]
    request_models: tuple[str, ...]
    response_model: str | None
    status_code: int | None
    deprecated: bool
    include_in_schema: bool | None


@dataclass(frozen=True)
class AppInfo:
    routes: tuple[RouteInfo, ...]
    middleware: tuple[str, ...]
    docs_url: str | None
    redoc_url: str | None
    openapi_url: str | None
    debug: bool

    def to_dict(self) -> AppData:
        return cast(AppData, asdict(self))


def _name(value: object) -> str:
    module = getattr(value, "__module__", type(value).__module__)
    name = getattr(value, "__qualname__", type(value).__qualname__)
    return f"{module}.{name}"


def _dependency_info(node: Dependant) -> DependencyInfo:
    return DependencyInfo(
        _name(node.call), node.use_cache, node.scope, tuple(node.oauth_scopes or ()),
        tuple(_dependency_info(child) for child in node.dependencies),
    )


def dependency_nodes(node: Dependant) -> Iterator[Dependant]:
    for child in node.dependencies:
        yield child
        yield from dependency_nodes(child)


def request_models(route: APIRoute) -> tuple[object, ...]:
    fields = get_flat_dependant(route.dependant, skip_repeats=True).body_params
    return tuple(field.field_info.annotation for field in {id(f): f for f in fields}.values())


def path_parameters(route: APIRoute) -> tuple[str, ...]:
    return tuple(dict.fromkeys(field.alias for field in route._flat_dependant.path_params))


_PARAMETER_NAME = re.compile(r"\{([a-zA-Z_][a-zA-Z_0-9]*)\}")
_CONVERTER_EXAMPLES = ("1", "1.5", "00000000-0000-0000-0000-000000000000", "example")


def _example_path(route: Route | Mount) -> str | None:
    values = {}
    for name, converter in route.param_convertors.items():
        example = next((value for value in _CONVERTER_EXAMPLES if re.fullmatch(converter.regex, value)), None)
        if example is None:
            return None
        values[name] = example
    return _PARAMETER_NAME.sub(lambda match: values[match[1]], route.path_format)


def shadowing_route(earlier_routes: Iterable[BaseRoute], route: APIRoute, method: str) -> Route | Mount | None:
    """Find an earlier route with a matching pattern or a shared concrete path."""
    candidate = _example_path(route)
    pattern = re.sub(r"\(\?P<[^>]+>", "(?:", route.path_regex.pattern)
    for earlier in earlier_routes:
        if not isinstance(earlier, (Route, Mount)):
            continue
        if isinstance(earlier, Route):
            if earlier.methods is not None and method not in earlier.methods:
                continue
            # Starlette uses a literal route before a general route for explicit exceptions.
            if not earlier.param_convertors:
                if not route.param_convertors and earlier.path == route.path:
                    return earlier
                continue
        earlier_pattern = re.sub(r"\(\?P<[^>]+>", "(?:", earlier.path_regex.pattern)
        if pattern == earlier_pattern:
            return earlier
        if (candidate is not None and route.path_regex.fullmatch(candidate)
                and earlier.path_regex.fullmatch(candidate)):
            return earlier
        earlier_example = _example_path(earlier)
        if (earlier_example is not None and earlier.path_regex.fullmatch(earlier_example)
                and route.path_regex.fullmatch(earlier_example)):
            return earlier
    return None


def is_builtin_route(route: BaseRoute) -> bool:
    endpoint = getattr(route, "endpoint", None)
    return (
        getattr(endpoint, "__module__", None) == "fastapi.applications"
        and getattr(endpoint, "__qualname__", "").startswith("FastAPI.setup.<locals>.")
    )


def _option(middleware: Middleware, name: str, position: int) -> object:
    if len(middleware.args) > position:
        return middleware.args[position]
    return middleware.kwargs.get(name)


def broad_cors(app: FastAPI) -> bool:
    for middleware in app.user_middleware:
        if isinstance(middleware.cls, type) and issubclass(middleware.cls, CORSMiddleware):
            origins = _option(middleware, "allow_origins", 0)
            regex = _option(middleware, "allow_origin_regex", 4)
            if isinstance(origins, Sequence) and "*" in origins:
                return True
            if isinstance(regex, str) and regex in {".*", ".+", "^.*$", "^.+$"}:
                return True
    return False


def has_host_restriction(app: FastAPI) -> bool:
    for middleware in app.user_middleware:
        if isinstance(middleware.cls, type) and issubclass(middleware.cls, TrustedHostMiddleware):
            hosts = _option(middleware, "allowed_hosts", 0)
            if isinstance(hosts, Sequence) and "*" not in hosts:
                return True
    return False


def inspect(app: FastAPI) -> AppInfo:
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    routes = []
    for order, route in enumerate(app.routes):
        api_route = route if isinstance(route, APIRoute) else None
        builtin = is_builtin_route(route)
        handler = getattr(route, "endpoint", None)
        routes.append(RouteInfo(
            order=order,
            kind="builtin" if builtin else type(route).__name__,
            path=getattr(route, "path", None),
            methods=tuple(sorted(getattr(route, "methods", None) or ())),
            handler=_name(handler) if handler is not None else None,
            path_parameters=path_parameters(api_route) if api_route is not None else (),
            dependencies=tuple(_dependency_info(node) for node in api_route.dependant.dependencies)
            if api_route is not None else (),
            request_models=tuple(_name(model) for model in request_models(api_route))
            if api_route is not None else (),
            response_model=_name(api_route.response_model)
            if api_route is not None and api_route.response_model is not None else None,
            status_code=api_route.status_code if api_route is not None else None,
            deprecated=bool(getattr(route, "deprecated", False)),
            include_in_schema=getattr(route, "include_in_schema", None),
        ))
    return AppInfo(
        tuple(routes), tuple(_name(m.cls) for m in app.user_middleware),
        app.docs_url, app.redoc_url, app.openapi_url, app.debug,
    )
