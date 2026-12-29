"""Collect a fixed set of observations from an authorization test runner."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, NotRequired, TypedDict, get_args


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


_observations: ContextVar[dict[str, list[AuthorizationEvidence]] | None] = ContextVar(
    "fasty_safety_authorization_evidence", default=None,
)


def record_authorization_evidence(
    case_name: str, *,
    condition: EvidenceCondition,
    http_statuses: tuple[int, ...],
    state_unchanged: bool | None = None,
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
    evidence = _observations.get()
    if evidence is not None:
        observation: AuthorizationEvidence = {"condition": condition, "http_statuses": http_statuses}
        if state_unchanged is not None:
            observation["state_unchanged"] = state_unchanged
        evidence.setdefault(case_name, []).append(observation)


@contextmanager
def capture_authorization_evidence() -> Iterator[dict[str, list[AuthorizationEvidence]]]:
    evidence: dict[str, list[AuthorizationEvidence]] = {}
    token = _observations.set(evidence)
    try:
        yield evidence
    finally:
        _observations.reset(token)
