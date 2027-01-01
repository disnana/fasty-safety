"""Collect a fixed set of observations from an authorization test runner."""

from _thread import LockType
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field
from enum import StrEnum
from threading import Lock
from typing import Literal, NotRequired, Protocol, TypedDict, TypeVar, get_args

from starlette.requests import Request
from starlette.types import Scope


EvidenceCondition = Literal[
    "anonymous", "allowed", "forbidden", "different_role", "missing_permission",
    "different_owner", "missing_owner", "missing_actor", "different_session", "owner_after_denial",
    "old_access", "old_refresh", "new_access", "concurrent",
]
_CONDITIONS = frozenset(get_args(EvidenceCondition))


class RequestBatch(TypedDict):
    id: int
    request_number: int
    concurrent: bool


class AuthorizationEvent(StrEnum):
    """Fixed application events that can be added to request evidence."""

    AUTHENTICATION_PASSED = "authentication_passed"
    AUTHENTICATION_REJECTED = "authentication_rejected"
    CONDITIONAL_UPDATE_STARTED = "conditional_update_started"
    CONDITIONAL_UPDATE_APPLIED = "conditional_update_applied"
    CONDITIONAL_UPDATE_CONFLICT = "conditional_update_conflict"


class RequestAuthorizationEvent(TypedDict):
    method: str
    path: str
    event: AuthorizationEvent
    sequence: NotRequired[int]


class AuthorizationEvidence(TypedDict):
    condition: EvidenceCondition
    http_statuses: tuple[int, ...]
    state_unchanged: NotRequired[bool]
    batch: NotRequired[RequestBatch]
    authorization_events: NotRequired[list[RequestAuthorizationEvent]]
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
    _events: list[RequestAuthorizationEvent] = field(default_factory=list)
    _scope: Scope | None = None
    _ambiguous: bool = False
    _active: bool = True
    _consumed: bool = False


_guard_index: ContextVar[tuple[object, GuardIndex] | None] = ContextVar("fasty_safety_guard_index", default=None)
_trace: ContextVar[GuardTrace | None] = ContextVar("fasty_safety_guard_trace", default=None)


@dataclass
class _EventSequence:
    lock: LockType = field(default_factory=Lock)
    value: int = 0

    def take(self) -> int:
        with self.lock:
            self.value += 1
            return self.value


_event_sequence: ContextVar[_EventSequence | None] = ContextVar("fasty_safety_event_sequence", default=None)


def guard_id(position: int) -> str:
    return f"check-{position + 1}"


def condition_id(guard: str, condition: str) -> str:
    return f"{guard}/{condition}"


@contextmanager
def observe_authorization_request() -> Iterator[GuardTrace]:
    """Capture application events and guard denials for one in-process request."""
    trace = GuardTrace()
    token = _trace.set(trace)
    try:
        yield trace
    finally:
        trace._active = False
        trace._scope = None
        _trace.reset(token)


def _request_trace(request: Request | None) -> tuple[GuardTrace, str] | None:
    trace = _trace.get()
    if request is None or trace is None or not trace._active:
        return None
    index = _guard_index.get()
    if index is None or request.scope.get("app") is not index[0]:
        return None
    path = getattr(request.scope.get("route"), "path", None)
    if not isinstance(path, str):
        return None
    if trace._scope is not None and trace._scope is not request.scope:
        trace._ambiguous = True
        return None
    trace._scope = request.scope
    return trace, path


def record_authorization_event(request: Request, event: AuthorizationEvent) -> None:
    """Observe an application's actual checkpoint during a captured test request."""
    if not isinstance(event, AuthorizationEvent):
        raise TypeError("event must be an AuthorizationEvent")
    target = _request_trace(request)
    if target is not None:
        trace, path = target
        observation: RequestAuthorizationEvent = {"method": request.method, "path": path, "event": event}
        sequence = _event_sequence.get()
        if sequence is not None:
            observation["sequence"] = sequence.take()
        trace._events.append(observation)


def _record_guard_denial(
    request: Request | None, guard: object, condition: EvidenceCondition, status_code: int,
) -> None:
    index = _guard_index.get()
    if index is None or request is None:
        return
    target = _request_trace(request)
    if target is None:
        return
    trace, path = target
    identifier = index[1].get((request.method, path, id(guard)))
    if identifier is None:
        return
    trace._decisions.append({
        "method": request.method, "path": path, "guard_id": identifier,
        "condition_id": condition_id(identifier, condition), "condition": condition, "status_code": status_code,
    })


@dataclass
class _EvidenceCollector:
    observations: dict[str, list[AuthorizationEvidence]] = field(default_factory=dict)
    lock: LockType = field(default_factory=Lock)
    active: bool = True

    def record(
        self, case_name: str, rows: list[AuthorizationEvidence], *, concurrent: bool | None = None,
    ) -> None:
        with self.lock:
            if not self.active:
                return
            previous = self.observations.setdefault(case_name, [])
            if concurrent is not None:
                batch_id = max((row["batch"]["id"] for row in previous if "batch" in row), default=0) + 1
                for number, row in enumerate(rows, 1):
                    row["batch"] = {"id": batch_id, "request_number": number, "concurrent": concurrent}
            previous.extend(rows)


_observations: ContextVar[_EvidenceCollector | None] = ContextVar(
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
    observation = _observation(condition, http_statuses, state_unchanged, guard_trace)
    collector = _observations.get()
    if collector is not None:
        collector.record(case_name, [observation])


def _observation(
    condition: EvidenceCondition, http_statuses: tuple[int, ...],
    state_unchanged: bool | None, guard_trace: GuardTrace | None,
) -> AuthorizationEvidence:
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
    observation: AuthorizationEvidence = {"condition": condition, "http_statuses": http_statuses}
    if state_unchanged is not None:
        observation["state_unchanged"] = state_unchanged
    if guard_trace is not None:
        observation["guard_decisions"] = [] if guard_trace._ambiguous else guard_trace._decisions.copy()
        if guard_trace._events and not guard_trace._ambiguous:
            observation["authorization_events"] = guard_trace._events.copy()
    return observation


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
    response, observation = _observe_request(send, condition, snapshot)
    collector = _observations.get()
    if collector is not None:
        collector.record(case_name, [observation])
    return response


def record_authorization_requests(
    case_name: str, requests: Sequence[Callable[[], ResponseT]], *,
    condition: EvidenceCondition, concurrent: bool = False,
) -> tuple[ResponseT, ...]:
    """Record a batch in submission order, with a separate trace for each request.

    In concurrent mode each request gets its own copy of the audit context.
    A failed callback leaves the batch unrecorded.
    """
    if not requests:
        raise ValueError("Supply at least one request")
    collector = _observations.get()
    token = _observations.set(None)
    sequence_token = _event_sequence.set(_EventSequence() if concurrent else None)
    try:
        if concurrent:
            with ThreadPoolExecutor() as executor:
                futures = [
                    executor.submit(copy_context().run, _observe_request, send, condition, None)
                    for send in requests
                ]
                results = [future.result() for future in futures]
        else:
            results = [_observe_request(send, condition, None) for send in requests]
    finally:
        _event_sequence.reset(sequence_token)
        _observations.reset(token)
    if collector is not None:
        collector.record(case_name, [row for _, row in results], concurrent=concurrent)
    return tuple(response for response, _ in results)


def _observe_request(
    send: Callable[[], ResponseT], condition: EvidenceCondition, snapshot: Callable[[], object] | None,
) -> tuple[ResponseT, AuthorizationEvidence]:
    before = snapshot() if snapshot is not None else None
    with observe_authorization_request() as trace:
        response = send()
        scope = trace._scope
        if scope is not None and (
            response.history or (response.request.method, response.request.url.path) !=
            (scope["method"], scope["path"])
        ):
            trace._ambiguous = True
    observation = _observation(
        condition, (response.status_code,), before == snapshot() if snapshot is not None else None, trace,
    )
    return response, observation


@contextmanager
def capture_authorization_evidence(
    app: object = None, index: GuardIndex | None = None,
) -> Iterator[dict[str, list[AuthorizationEvidence]]]:
    collector = _EvidenceCollector()
    token = _observations.set(collector)
    guard_token = _guard_index.set((app, index) if index is not None else None)
    try:
        yield collector.observations
    finally:
        with collector.lock:
            collector.active = False
        _guard_index.reset(guard_token)
        _observations.reset(token)
