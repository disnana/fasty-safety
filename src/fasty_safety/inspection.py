"""FastAPI compatibility adapter for registered routes and dependencies."""

from collections.abc import Iterable, Iterator, Sequence
from copy import copy
from dataclasses import asdict, dataclass, replace
import re
from typing import Literal, NotRequired, TypedDict, cast, get_args, get_origin

from annotated_types import Len, MaxLen, MinLen
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from pydantic import BaseModel, StringConstraints
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import BaseRoute, Mount, Route


InputKind = Literal["body", "query", "path", "header", "cookie", "request", "connection"]


class InputData(TypedDict):
    source: InputKind
    name: str


@dataclass(frozen=True)
class InputSource:
    """A declared parameter, without its value, default, or contents."""

    source: InputKind
    name: str


class DependencyData(TypedDict):
    input_sources: tuple[InputData, ...]
    callable: str
    use_cache: bool
    scope: str | None
    security_scopes: tuple[str, ...]
    dependencies: tuple["DependencyData", ...]


class RouteData(TypedDict):
    input_sources: tuple[InputData, ...]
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
    input_sources: tuple[InputSource, ...] = ()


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
    input_sources: tuple[InputSource, ...] = ()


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


def _model_name(model: object) -> str | None:
    if model is None:
        return None
    origin = get_origin(model)
    args = get_args(model)
    if origin is None:
        # Pydantic-generated generic names may embed the repr of a Literal.
        if not isinstance(model, type) or not issubclass(model, BaseModel):
            return _name(model)
        metadata = getattr(model, "__pydantic_generic_metadata__", {})
        origin = metadata.get("origin")
        if origin is None:
            return _name(model)
        args = metadata["args"]
    # A type annotation can contain arbitrary literal values. Record type names only.
    arguments = [
        _model_name(argument) or "None"
        if isinstance(argument, type) or get_origin(argument) is not None else "..."
        for argument in args
    ]
    return f"{_name(origin)}[{', '.join(arguments)}]"


class ModelField(TypedDict):
    name: str
    type: str
    required: NotRequired[bool]
    min_length: NotRequired[int]
    max_length: NotRequired[int]


FieldIndex = dict[str, list[ModelField]]


def _model_fields(
    roots: Iterable[object], *, output: bool, aliases: bool,
    cache: dict[tuple[type[BaseModel], bool, bool], tuple[list[ModelField], list[object]]],
) -> FieldIndex:
    """Collect model shapes without serializing defaults, examples, or schema metadata."""
    result: FieldIndex = {}
    pending = list(roots)
    while pending:
        model = pending.pop()
        if not isinstance(model, type) or not issubclass(model, BaseModel):
            pending.extend(get_args(model))
            continue
        label = _model_name(model) or "None"
        if label in result:
            continue
        key = (model, output, aliases)
        if key in cache:
            result[label], cached_children = cache[key]
            pending.extend(cached_children)
            continue
        fields: list[ModelField] = []
        children: list[object] = []
        for name, field in model.model_fields.items():
            if output and field.exclude:
                continue
            children.append(field.annotation)
            alias = field.serialization_alias if output else field.validation_alias
            public_name = alias if aliases and isinstance(alias, str) else name
            entry: ModelField = {"name": public_name, "type": _model_name(field.annotation) or "None"}
            if not output:
                entry["required"] = field.is_required()
                for constraint in field.metadata:
                    if isinstance(constraint, (MinLen, Len, StringConstraints)) and constraint.min_length is not None:
                        entry["min_length"] = constraint.min_length
                    if isinstance(constraint, (MaxLen, Len, StringConstraints)) and constraint.max_length is not None:
                        entry["max_length"] = constraint.max_length
            fields.append(entry)
        if output:
            for name, computed in model.model_computed_fields.items():
                children.append(computed.return_type)
                fields.append({
                    "name": computed.alias if aliases and computed.alias else name,
                    "type": _model_name(computed.return_type) or "None",
                })
        cache[key] = fields, children
        result[label] = fields
        pending.extend(children)
    return result


class ObservedModels(TypedDict):
    request_fields: NotRequired[FieldIndex]
    response_fields: NotRequired[FieldIndex]
    request_models: list[str]
    response_model: str | None


def observed_models(app: FastAPI) -> dict[tuple[str, str], list[ObservedModels]]:
    """Index registered body and response types without expanding dependency metadata."""
    index: dict[tuple[str, str], list[ObservedModels]] = {}
    cache: dict[tuple[type[BaseModel], bool, bool], tuple[list[ModelField], list[object]]] = {}
    for route in effective_routes(app):
        if isinstance(route, APIRoute):
            bodies = request_models(route)
            models: ObservedModels = {
                "request_models": [_model_name(body) or "None" for body in bodies],
                "response_model": _model_name(route.response_model),
            }
            inputs = _model_fields(bodies, output=False, aliases=True, cache=cache)
            outputs = _model_fields(
                [route.response_model], output=True, aliases=route.response_model_by_alias, cache=cache,
            )
            if inputs:
                models["request_fields"] = inputs
            if outputs:
                models["response_fields"] = outputs
            for method in route.methods or ():
                index.setdefault((method, route.path), []).append(models)
    return index


def _body_names(route: APIRoute) -> list[str]:
    return [_model_name(model) or "None" for model in request_models(route)]


def effective_routes(app: FastAPI) -> Iterator[BaseRoute]:
    """Resolve included routers without modifying FastAPI's shared route objects."""
    for route in app.routes:
        contexts = getattr(route, "effective_route_contexts", None)
        if not callable(contexts):
            yield route
            continue
        for context in contexts():
            original = context.original_route
            if not isinstance(original, APIRoute):
                yield context.starlette_route or original
                continue
            resolved = copy(original)
            for name in ("path", "path_format", "path_regex", "param_convertors", "dependant",
                         "deprecated", "include_in_schema", "status_code", "response_model"):
                setattr(resolved, name, getattr(context, name))
            yield resolved


def dependency_scopes(node: Dependant) -> tuple[str, ...]:
    if hasattr(node, "own_oauth_scopes"):
        parents = getattr(node, "parent_oauth_scopes", None) or ()
        own = getattr(node, "own_oauth_scopes", None) or ()
        return tuple(dict.fromkeys((*parents, *own)))
    return tuple(getattr(node, "security_scopes", None) or ())


def _inputs(node: Dependant) -> tuple[InputSource, ...]:
    sources = [InputSource("body", field.name) for field in node.body_params]
    sources.extend(InputSource("query", field.name) for field in node.query_params)
    sources.extend(InputSource("path", field.name) for field in node.path_params)
    sources.extend(InputSource("header", field.name) for field in node.header_params)
    sources.extend(InputSource("cookie", field.name) for field in node.cookie_params)
    if node.request_param_name:
        sources.append(InputSource("request", node.request_param_name))
    if node.http_connection_param_name:
        sources.append(InputSource("connection", node.http_connection_param_name))
    return tuple(sources)


_DependencyIndex = dict[tuple[object, ...], DependencyInfo]


def _dependency_info(node: Dependant, index: _DependencyIndex | None) -> DependencyInfo:
    children = tuple(_dependency_info(child, index) for child in node.dependencies)
    info = DependencyInfo(
        _name(node.call), node.use_cache, node.scope, dependency_scopes(node), children, _inputs(node),
    )
    if index is None:
        return info
    # Intern declarations only. Equal names do not imply equal callables or one execution.
    key = (id(node.call), info.use_cache, info.scope, info.security_scopes,
           info.input_sources, tuple(map(id, children)))
    return index.setdefault(key, info)


def compact_inspection(app: FastAPI) -> dict[str, object]:
    """Serialize dependency declarations once, preserving every edge in route order."""
    index: _DependencyIndex = {}
    info = _inspect(app, dependency_index=index)
    ids = {id(node): i for i, node in enumerate(index.values())}

    def with_refs(node: DependencyInfo | RouteInfo) -> dict[str, object]:
        data = asdict(replace(node, dependencies=()))
        data["dependencies"] = [ids[id(child)] for child in node.dependencies]
        return data

    return {
        **asdict(replace(info, routes=())),
        "routes": [with_refs(route) for route in info.routes],
        "dependency_catalog": [with_refs(dep) for dep in index.values()],
    }


def dependency_nodes(node: Dependant) -> Iterator[Dependant]:
    for child in node.dependencies:
        yield child
        yield from dependency_nodes(child)


def request_models(route: APIRoute) -> tuple[object, ...]:
    nodes = (route.dependant, *dependency_nodes(route.dependant))
    seen = set()
    models: list[object] = []
    for node in nodes:
        key = (id(node.call), dependency_scopes(node), node.scope)
        if key not in seen:
            seen.add(key)
            models.extend(field.field_info.annotation for field in node.body_params)
    return tuple(models)


def path_parameters(route: APIRoute) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        field.alias for node in (route.dependant, *dependency_nodes(route.dependant))
        for field in node.path_params
    ))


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


@dataclass(frozen=True)
class _RoutePattern:
    route: Route | Mount
    pattern: str
    example: str | None

    @classmethod
    def build(cls, route: Route | Mount) -> "_RoutePattern":
        pattern = re.sub(r"\(\?P<[^>]+>", "(?:", route.path_regex.pattern)
        example = _example_path(route)
        if example is not None and not route.path_regex.fullmatch(example):
            example = None
        return cls(route, pattern, example)


class RouteIndex:
    """Keep route order and computed patterns for a single audit or registration."""

    def __init__(self, routes: Iterable[BaseRoute] = ()) -> None:
        self._literal: dict[str, list[tuple[int, Route]]] = {}
        self._dynamic: list[_RoutePattern] = []
        for route in routes:
            self.add(route)

    def add(self, route: BaseRoute) -> None:
        if isinstance(route, Route) and not route.param_convertors:
            # Only dynamic routes before this literal can take precedence over it.
            self._literal.setdefault(route.path, []).append((len(self._dynamic), route))
        elif isinstance(route, (Route, Mount)):
            self._dynamic.append(_RoutePattern.build(route))

    def shadowing_route(self, route: APIRoute, method: str) -> Route | Mount | None:
        limit = len(self._dynamic)
        literal = None
        if not route.param_convertors:
            for position, earlier in self._literal.get(route.path, ()):
                if earlier.methods is None or method in earlier.methods:
                    limit, literal = position, earlier
                    break
        if not limit:
            return literal
        candidate = _RoutePattern.build(route)
        for index in range(limit):
            prior = self._dynamic[index]
            previous = prior.route
            if isinstance(previous, Route) and previous.methods is not None and method not in previous.methods:
                continue
            if candidate.pattern == prior.pattern:
                return previous
            if candidate.example is not None and previous.path_regex.fullmatch(candidate.example):
                return previous
            if prior.example is not None and route.path_regex.fullmatch(prior.example):
                return previous
        return literal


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


def inspect(app: FastAPI, *, route_key: tuple[str, str] | None = None) -> AppInfo:
    return _inspect(app, {route_key} if route_key is not None else None)


def _inspect(
    app: FastAPI, route_keys: set[tuple[str, str]] | None = None, *,
    dependency_index: _DependencyIndex | None = None,
    matched_routes: dict[int, BaseRoute] | None = None,
) -> AppInfo:
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    routes = []
    for order, route in enumerate(effective_routes(app)):
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None) or ()
        if route_keys is not None and (path is None or not any((method, path) in route_keys for method in methods)):
            continue
        if matched_routes is not None:
            matched_routes[order] = route
        api_route = route if isinstance(route, APIRoute) else None
        builtin = is_builtin_route(route)
        handler = getattr(route, "endpoint", None)
        routes.append(RouteInfo(
            order=order,
            kind="builtin" if builtin else type(route).__name__,
            path=path,
            methods=tuple(sorted(methods)),
            handler=_name(handler) if handler is not None else None,
            input_sources=_inputs(api_route.dependant) if api_route is not None else (),
            path_parameters=path_parameters(api_route) if api_route is not None else (),
            dependencies=tuple(_dependency_info(node, dependency_index) for node in api_route.dependant.dependencies)
            if api_route is not None else (),
            request_models=tuple(_body_names(api_route))
            if api_route is not None else (),
            response_model=_model_name(api_route.response_model)
            if api_route is not None and api_route.response_model is not None else None,
            status_code=api_route.status_code if api_route is not None else None,
            deprecated=bool(getattr(route, "deprecated", False)),
            include_in_schema=getattr(route, "include_in_schema", None),
        ))
    return AppInfo(
        tuple(routes), tuple(_name(m.cls) for m in app.user_middleware),
        app.docs_url, app.redoc_url, app.openapi_url, app.debug,
    )
