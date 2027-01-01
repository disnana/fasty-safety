from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, StrEnum
from types import GenericAlias, ModuleType, UnionType
from typing import ClassVar, Final, Literal, ParamSpec, TypeVar, cast

from fastapi.params import Depends
from pydantic import BaseModel
from starlette.routing import compile_path

from ._i18n import Language, LanguageSetting

_MethodName = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"]


class RouteMethod(str):
    """An HTTP method constant that can also declare an endpoint base."""

    def __new__(cls, method: _MethodName) -> "RouteMethod":
        return super().__new__(cls, method)

    def __call__(self, path: str) -> type["Endpoint"]:
        if not isinstance(path, str) or not path.startswith("/"):
            raise ValueError("Endpoint path must start with '/'")
        compile_path(path)
        return type(f"_{self}Endpoint", (Endpoint,), {
            "__module__": __name__,
            "_route_shorthand": (self, path),
        })


HTTPMethod = _MethodName | RouteMethod
GET: Final = RouteMethod("GET")
POST: Final = RouteMethod("POST")
PUT: Final = RouteMethod("PUT")
PATCH: Final = RouteMethod("PATCH")
DELETE: Final = RouteMethod("DELETE")
HEAD: Final = RouteMethod("HEAD")
OPTIONS: Final = RouteMethod("OPTIONS")
TRACE: Final = RouteMethod("TRACE")
_METHODS = {GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS, TRACE}


class Auth(StrEnum):
    UNDEFINED = "undefined"
    PUBLIC = "public"
    REQUIRED = "required"


class AuthorizationOutcome(StrEnum):
    ANONYMOUS = "anonymous"
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"


class Mode(StrEnum):
    WARN = "warn"
    STRICT = "strict"
    OFF = "off"


class Security(StrEnum):
    DOCS = "SEC001"
    REDOC = "SEC002"
    OPENAPI = "SEC003"
    DEBUG = "SEC004"
    CORS = "SEC005"
    TRUSTED_HOST = "SEC006"
    AUTH_UNDEFINED = "SEC008"
    MISSING_DEPENDENCY = "SEC009"
    UNDESIGNED_ROUTE = "SEC010"
    AUTH_MISMATCH = "SEC013"
    UNMAPPED_AUTHORIZATION = "SEC014"
    PUBLIC_PURPOSE = "SEC015"
    MISSING_ROUTE = "DES001"
    CONTRACT_MISMATCH = "DES002"
    RESPONSE_MODEL = "DES003"
    UNSUPPORTED_ROUTE = "INS001"
    AMBIGUOUS_ROUTE = "INS002"


@dataclass(frozen=True)
class Ignore:
    rule: Security
    reason: str = ""
    location: str | None = None


class Config:
    mode: ClassVar[Mode] = Mode.WARN
    language: ClassVar[LanguageSetting] = Language.AUTO
    require_behavior_tests: ClassVar[bool] = False
    require_unchanged_on_denial: ClassVar[bool] = False
    require_guard_evidence: ClassVar[bool] = False
    require_concurrent_update_evidence: ClassVar[Sequence[str]] = ()
    strict_ignores: ClassVar[bool] = False
    require_public_purpose: ClassVar[bool] = False
    require_response_model: ClassVar[bool] = False
    ignore: ClassVar[Security | Ignore | Sequence[Security | Ignore]] = ()


Dependency = Callable[..., object] | Depends
PolicyValue = str | Enum
ResponseModel = type[object] | GenericAlias | UnionType
_Params = ParamSpec("_Params")
_Result = TypeVar("_Result")


@dataclass(frozen=True, kw_only=True)
class Authorization:
    """Rejecting FastAPI dependencies paired with declarations made by one class."""

    roles: Dependency | None = None
    plans: Dependency | None = None
    permissions: Dependency | None = None


class Endpoint:
    """Declare a route with method and path. Use a static handler or @Route.bind.

    Prefer class Route(Endpoint, method=GET, path="/items") for IDE completion.
    Set auth explicitly or inherit it from a shared policy.
    """

    prefix: ClassVar[str] = ""
    method: ClassVar[HTTPMethod | None] = None
    path: ClassVar[str | None] = None
    purpose: ClassVar[str | None] = None
    description: ClassVar[str | None] = None
    auth: ClassVar[Auth] = Auth.UNDEFINED
    dependencies: ClassVar[Dependency | Sequence[Dependency]] = ()
    checks: ClassVar[Dependency | Sequence[Dependency]] = ()
    roles: ClassVar[PolicyValue | Sequence[PolicyValue]] = ()
    plans: ClassVar[PolicyValue | Sequence[PolicyValue]] = ()
    permissions: ClassVar[PolicyValue | Sequence[PolicyValue]] = ()
    authorization: ClassVar[Authorization | None] = None
    authorization_cases: ClassVar[Sequence[str]] = ()
    request: ClassVar[type[BaseModel] | None] = None
    response: ClassVar[ResponseModel | None] = None
    status_code: ClassVar[int | None] = None
    deprecated: ClassVar[bool | None] = None
    # An implicit class attribute also allows a typed staticmethod override in Pyright.
    handler: Callable[..., object] | None = None

    def __init_subclass__(
        cls, *, method: HTTPMethod | None = None, path: str | None = None,
    ) -> None:
        super().__init_subclass__()
        routes = [base.__dict__["_route_shorthand"] for base in cls.__bases__
                  if "_route_shorthand" in base.__dict__]
        if routes:
            if len(routes) > 1 or method is not None or path is not None:
                raise TypeError(f"{cls.__name__}: declare one shorthand route")
            method, path = cast(tuple[RouteMethod, str], routes[0])
        if method is not None:
            if "method" in vars(cls):
                raise TypeError(f"{cls.__name__}: declare method once")
            cls.method = method
        if path is not None:
            if "path" in vars(cls):
                raise TypeError(f"{cls.__name__}: declare path once")
            cls.path = path

    @classmethod
    def bind(cls, handler: Callable[_Params, _Result]) -> Callable[_Params, _Result]:
        """Attach a separate handler and preserve its parameter and return types."""
        if not callable(handler):
            raise TypeError("The endpoint handler must be callable")
        if cls.__dict__.get("handler") is not None:
            raise ValueError(f"{cls.__name__} already has a handler")
        cls.handler = staticmethod(handler)
        return handler


Design = ModuleType | type[Endpoint] | Iterable[type[Endpoint]]


def _items(value: object, scalar_types: type | tuple[type, ...]) -> tuple[object, ...]:
    if isinstance(value, scalar_types):
        return (value,)
    if not isinstance(value, Sequence):
        raise TypeError("Expected a single value or a sequence")
    return tuple(value)


@dataclass(frozen=True)
class DeclaredDependency:
    dependency: Depends
    declared_by: type[Endpoint]
    attribute: str


@dataclass(frozen=True)
class EndpointSpec:
    declaration: type[Endpoint]
    method: str
    path: str
    dependencies: tuple[Depends, ...]
    checks: tuple[Depends, ...]
    unmapped: tuple[str, ...]
    authorization_cases: tuple[str, ...]
    auth_conflict: bool
    dependency_sources: tuple[DeclaredDependency, ...]

    @property
    def key(self) -> tuple[str, str]:
        return self.method, self.path

    def authorization_case_name(self, outcome: AuthorizationOutcome) -> str:
        return f"{self.method} {self.path} [{outcome}]"

    def required_authorization_cases(self) -> tuple[str, ...]:
        cases = dict.fromkeys(self.authorization_cases)
        if self.declaration.auth is Auth.REQUIRED:
            cases[self.authorization_case_name(AuthorizationOutcome.ANONYMOUS)] = None
            cases[self.authorization_case_name(AuthorizationOutcome.ALLOWED)] = None
            if self.checks or self.unmapped:
                cases[self.authorization_case_name(AuthorizationOutcome.FORBIDDEN)] = None
        return tuple(cases)


EndpointSpecs = dict[tuple[str, str], EndpointSpec]


def endpoint_specs(design: Design) -> EndpointSpecs:
    declarations: Iterable[type[Endpoint]]
    if isinstance(design, ModuleType):
        declarations = (
            value for value in vars(design).values()
            if isinstance(value, type) and issubclass(value, Endpoint)
            and value.__module__ == design.__name__
        )
    elif isinstance(design, type):
        declarations = (design,)
    else:
        declarations = design

    specs: dict[tuple[str, str], EndpointSpec] = {}
    for declaration in dict.fromkeys(declarations):
        if not isinstance(declaration, type) or not issubclass(declaration, Endpoint):
            raise TypeError("Design entries must be Endpoint subclasses")
        method = declaration.__dict__.get("method")
        path = declaration.__dict__.get("path")
        if method is None and path is None:
            continue
        if not isinstance(method, str) or method not in _METHODS:
            raise ValueError(f"{declaration.__name__}: declare a supported HTTP method")
        if not isinstance(path, str) or not path.startswith("/"):
            raise ValueError(f"{declaration.__name__}: declare a path starting with '/'")
        prefix = declaration.prefix
        if not isinstance(prefix, str) or (prefix and (
            not prefix.startswith("/") or prefix.endswith("/") or "//" in prefix
            or any(char in prefix for char in "?#")
        )):
            raise ValueError(f"{declaration.__name__}: use an empty prefix or a path like '/admin'")
        path = prefix + path
        # Literal paths have no Starlette parameter converters to validate.
        if "{" in path:
            compile_path(path)
        if not isinstance(declaration.auth, Auth):
            raise TypeError(f"{declaration.__name__}: auth must be an Auth value")

        bases = [base for base in reversed(declaration.__mro__) if issubclass(base, Endpoint)]
        dependencies = _dependencies(bases, "dependencies")
        checks, unmapped = _authorization(bases)
        cases = _authorization_cases(bases)
        conflict = declaration.auth is not Auth.REQUIRED and any(
            base.__dict__.get("auth") is Auth.REQUIRED for base in bases
        )
        spec = EndpointSpec(
            declaration, method, path, tuple(item.dependency for item in dependencies),
            tuple(item.dependency for item in checks), unmapped, cases, conflict, dependencies + checks,
        )
        if spec.key in specs:
            raise ValueError(f"Duplicate endpoint design: {method} {path}")
        specs[spec.key] = spec
    return specs


def _as_dependency(value: object, label: str) -> Depends:
    if isinstance(value, Depends) and callable(value.dependency):
        return value
    if callable(value):
        return Depends(value)
    raise TypeError(f"{label} must specify a callable dependency")


def _dependencies(bases: list[type[Endpoint]], name: str) -> tuple[DeclaredDependency, ...]:
    dependencies: list[DeclaredDependency] = []
    for base in bases:
        declared = base.__dict__.get(name, ())
        values = (declared,) if callable(declared) else _items(declared, Depends)
        for value in values:
            dependency = _as_dependency(value, f"{base.__name__}.{name}")
            if not any(item.dependency == dependency for item in dependencies):
                dependencies.append(DeclaredDependency(dependency, base, name))
    return tuple(dependencies)


def _authorization(bases: list[type[Endpoint]]) -> tuple[tuple[DeclaredDependency, ...], tuple[str, ...]]:
    checks = list(_dependencies(bases, "checks"))
    unmapped: dict[str, None] = {}
    for base in bases:
        binding = base.__dict__.get("authorization")
        if binding is not None and not isinstance(binding, Authorization):
            raise TypeError(f"{base.__name__}.authorization must be an Authorization")
        for name in ("roles", "plans", "permissions"):
            values = _items(base.__dict__.get(name, ()), (str, Enum))
            guard = getattr(binding, name, None)
            if any(not isinstance(value, (str, Enum)) for value in values):
                raise TypeError(f"{base.__name__}.{name} values must be strings or Enum members")
            if not values and guard is not None:
                raise ValueError(f"{base.__name__}: {name} must be declared alongside its authorization binding")
            if values and guard is None:
                unmapped[name] = None
            if guard is not None:
                dependency = _as_dependency(guard, f"{base.__name__}.authorization.{name}")
                if not any(item.dependency == dependency for item in checks):
                    checks.append(DeclaredDependency(dependency, base, f"authorization.{name}"))
    return tuple(checks), tuple(unmapped)


def _authorization_cases(bases: list[type]) -> tuple[str, ...]:
    cases: dict[str, None] = {}
    for base in bases:
        declared = base.__dict__.get("authorization_cases", ())
        if not isinstance(declared, Sequence) or isinstance(declared, str):
            raise TypeError(f"{base.__name__}.authorization_cases must be a sequence of case names")
        for name in declared:
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{base.__name__}.authorization_cases requires nonempty case names")
            cases[name] = None
    return tuple(cases)
