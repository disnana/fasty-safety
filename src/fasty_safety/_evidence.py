"""Collect a fixed set of observations from an authorization test runner."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, NotRequired, Protocol, TypedDict, TypeVar, get_args

from starlette.requests import Request
from starlette.types import Scope


EvidenceCondition = Literal[
    "anonymous", "allowed", "forbidden", "different_role", "missing_permission",
    "different_owner", "missing_owner", "missing_actor", "different_session", "owner_after_denial",
    "old_access", "old_refresh", "new_access", "concurrent",
]
_CONDITIONS = frozenset(get_args(EvidenceCondition))


class AuthorizationEvidence(TypedDict):
    condition: EvidenceCondition
    http_statuses: tuple[int, ...]
    state_unchanged: NotRequired[bool]
    guard_decisions: NotRequired[list['GuardDecision']]


class GuardDecision(TypedDict):
    method: str
    path: str
    guard_id: str
    condition_id: str
    condition: EvidenceCondition
    status_code: int


GuardIndex = dict[tuple[str, str, int], str]


@dataclass
class GuardTrace:
    _decisions: list[GuardDecision] = field(default_factory=list)
    _scope: Scope | None = None
    _ambiguous: bool = False
    _active: bool = True
    _consumed: bool = False


_guard_index: ContextVar[tuple[object, GuardIndex] | None] = ContextVar("fasty_safety_guard_index", default=None)
_trace: ContextVar[GuardTrace | None] = ContextVar("fasty_safety_guard_trace", default=None)


def guard_id(position: int) -> str:
    return f"check-{position + 1}"


def condition_id(guard: str, condition: str) -> str:
    return f"{guard}/{condition}"


@contextmanager
def observe_authorization_request() -> Iterator[GuardTrace]:
    """Capture standard guard denials for one in-process HTTP request."""
    trace = GuardTrace()
    token = _trace.set(trace)
    try:
        yield trace
    finally:
        trace._active = False
        trace._scope = None
        _trace.reset(token)


def _record_guard_denial(
    request: Request | None, guard: object, condition: EvidenceCondition, status_code: int,
) -> None:
    trace = _trace.get()
    if request is None or trace is None or not trace._active:
        return
    index = _guard_index.get()
    if index is None or request.scope.get("app") is not index[0]:
        return
    path = getattr(request.scope.get("route"), "path", None)
    if not isinstance(path, str):
        return
    identifier = index[1].get((request.method, path, id(guard)))
    if identifier is None:
        return
    if trace._scope is not None and trace._scope is not request.scope:
        trace._ambiguous = True
        return
    trace._scope = request.scope
    trace._decisions.append({
        "method": request.method, "path": path, "guard_id": identifier,
        "condition_id": condition_id(identifier, condition), "condition": condition, "status_code": status_code,
    })


_observations: ContextVar[dict[str, list[AuthorizationEvidence]] | None] = ContextVar(
    "fasty_safety_authorization_evidence", default=None,
)


def record_authorization_evidence(
    case_name: str, *,
    condition: EvidenceCondition,
    http_statuses: tuple[int, ...],
    state_unchanged: bool | None = None,
    guard_trace: GuardTrace | None = None,
) -> None:
    """Record observed status codes and an optional state comparison for one NilTest case."""
    if type(condition) is not str or condition not in _CONDITIONS:
        raise ValueError("Unknown authorization evidence condition")
    if type(http_statuses) is not tuple or not http_statuses or any(
        type(code) is not int or not 100 <= code <= 599 for code in http_statuses
    ):
        raise ValueError("Authorization evidence requires a tuple of HTTP status codes")
    if state_unchanged is not None and type(state_unchanged) is not bool:
        raise TypeError("state_unchanged must be a bool")
    if guard_trace is not None:
        if guard_trace._active or guard_trace._consumed or len(http_statuses) != 1:
            raise ValueError("Record a completed guard trace once with one HTTP status")
        guard_trace._consumed = True
    evidence = _observations.get()
    if evidence is not None:
        observation: AuthorizationEvidence = {"condition": condition, "http_statuses": http_statuses}
        if state_unchanged is not None:
            observation["state_unchanged"] = state_unchanged
        if guard_trace is not None:
            observation["guard_decisions"] = [] if guard_trace._ambiguous else guard_trace._decisions.copy()
        evidence.setdefault(case_name, []).append(observation)


class _ResponseURL(Protocol):
    @property
    def path(self) -> str: ...


class _ResponseRequest(Protocol):
    @property
    def method(self) -> str: ...

    @property
    def url(self) -> _ResponseURL: ...


class _Response(Protocol):
    @property
    def request(self) -> _ResponseRequest: ...

    @property
    def status_code(self) -> int: ...

    @property
    def history(self) -> Sequence[object]: ...


ResponseT = TypeVar("ResponseT", bound=_Response)


def record_authorization_request(
    case_name: str, send: Callable[[], ResponseT], *, condition: EvidenceCondition,
    snapshot: Callable[[], object] | None = None,
) -> ResponseT:
    """Send one in-process request and record the actual response and guard decisions.

    Pass a snapshot function returning an immutable value to record state equality.
    The response is returned unchanged so the test can assert its behavior.
    """
    before = snapshot() if snapshot is not None else None
    with observe_authorization_request() as trace:
        response = send()
        scope = trace._scope
        if scope is not None and (
            response.history or (response.request.method, response.request.url.path) !=
            (scope["method"], scope["path"])
        ):
            trace._ambiguous = True
    record_authorization_evidence(
        case_name, condition=condition, http_statuses=(response.status_code,),
        state_unchanged=before == snapshot() if snapshot is not None else None, guard_trace=trace,
    )
    return response


@contextmanager
def capture_authorization_evidence(
    app: object = None, index: GuardIndex | None = None,
) -> Iterator[dict[str, list[AuthorizationEvidence]]]:
    evidence: dict[str, list[AuthorizationEvidence]] = {}
    token = _observations.set(evidence)
    guard_token = _guard_index.set((app, index) if index is not None else None)
    try:
        yield evidence
    finally:
        _guard_index.reset(guard_token)
        _observations.reset(token)
