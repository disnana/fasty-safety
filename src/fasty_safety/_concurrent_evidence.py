"""Verify configured concurrent conditional-update cases."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Literal, NotRequired, TypedDict

from ._evidence import AuthorizationEvent, AuthorizationEvidence
from .design import EndpointSpecs


ConcurrentUpdateReason = Literal[
    "unbound_concurrent_case", "ambiguous_concurrent_case", "niltest_not_run",
    "concurrent_case_not_passed", "missing_concurrent_batch", "invalid_concurrent_batch",
    "unexpected_concurrent_statuses", "concurrent_route_mismatch", "concurrent_authentication_rejected",
    "missing_concurrent_authentication", "missing_update_applied", "missing_update_conflict",
    "unexpected_concurrent_events", "missing_update_start", "invalid_concurrent_event_order",
]


class ConcurrentUpdateProblem(TypedDict):
    case_name: str
    reason: ConcurrentUpdateReason
    method: NotRequired[str]
    path: NotRequired[str]
    batch_id: NotRequired[int]
    request_number: NotRequired[int]


class ConcurrentUpdateReview(TypedDict):
    passed: bool
    required_count: int
    verified_count: int
    problems: list[ConcurrentUpdateProblem]


class _BatchRequest(TypedDict):
    number: int
    observation: AuthorizationEvidence


def _request_problem(
    route: tuple[str, str], row: AuthorizationEvidence, expected: AuthorizationEvent,
) -> ConcurrentUpdateReason | None:
    events = row.get("authorization_events", [])
    if any((event["method"], event["path"]) != route for event in events):
        return "concurrent_route_mismatch"
    kinds = [event["event"] for event in events]
    if AuthorizationEvent.AUTHENTICATION_REJECTED in kinds:
        return "concurrent_authentication_rejected"
    if AuthorizationEvent.AUTHENTICATION_PASSED not in kinds:
        return "missing_concurrent_authentication"
    if expected not in kinds:
        return "missing_update_applied" if expected is AuthorizationEvent.CONDITIONAL_UPDATE_APPLIED else (
            "missing_update_conflict"
        )
    if AuthorizationEvent.CONDITIONAL_UPDATE_STARTED not in kinds:
        return "missing_update_start"
    if kinds != [
        AuthorizationEvent.AUTHENTICATION_PASSED, AuthorizationEvent.CONDITIONAL_UPDATE_STARTED, expected,
    ] or row.get("guard_decisions"):
        return "unexpected_concurrent_events"
    return None


def _batch_problem(
    route: tuple[str, str], batch: list[_BatchRequest],
) -> tuple[ConcurrentUpdateReason, int | None] | None:
    if len(batch) != 2 or {request["number"] for request in batch} != {1, 2}:
        return "invalid_concurrent_batch", None
    codes = [item["observation"]["http_statuses"] for item in batch]
    if codes.count((401,)) != 1 or sum(len(code) == 1 and 200 <= code[0] < 300 for code in codes) != 1:
        return "unexpected_concurrent_statuses", None
    for item in sorted(batch, key=lambda request: request["number"]):
        row = item["observation"]
        expected = (
            AuthorizationEvent.CONDITIONAL_UPDATE_CONFLICT if row["http_statuses"] == (401,)
            else AuthorizationEvent.CONDITIONAL_UPDATE_APPLIED
        )
        reason = _request_problem(route, row, expected)
        if reason is not None:
            return reason, item["number"]
    sequences = [
        [event.get("sequence", 0) for event in item["observation"]["authorization_events"]]
        for item in batch
    ]
    if (
        any(numbers != sorted(numbers) for numbers in sequences)
        or sorted(number for numbers in sequences for number in numbers) != [1, 2, 3, 4, 5, 6]
        or max(numbers[0] for numbers in sequences) >= min(numbers[1] for numbers in sequences)
    ):
        return "invalid_concurrent_event_order", None
    return None


def review_concurrent_updates(
    requirements: Sequence[str], specs: EndpointSpecs,
    statuses: dict[str, list[str]] | None, evidence: dict[str, list[AuthorizationEvidence]],
) -> ConcurrentUpdateReview:
    if isinstance(requirements, str) or any(type(name) is not str or not name.strip() for name in requirements):
        raise ValueError("require_concurrent_update_evidence expects a sequence of nonempty NilTest case names")
    by_case: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key, spec in specs.items():
        for name in spec.required_authorization_cases():
            by_case[name].append(key)
    names = dict.fromkeys(requirements)
    problems: list[ConcurrentUpdateProblem] = []
    verified = 0
    for name in names:
        routes = by_case[name]
        if len(routes) != 1:
            problems.append({
                "case_name": name,
                "reason": "ambiguous_concurrent_case" if routes else "unbound_concurrent_case",
            })
            continue
        route, = routes
        method, path = route
        if statuses is None or statuses.get(name) != ["passed"]:
            problems.append({
                "case_name": name, "method": method, "path": path,
                "reason": "niltest_not_run" if statuses is None else "concurrent_case_not_passed",
            })
            continue
        batches: dict[int, list[_BatchRequest]] = defaultdict(list)
        for row in evidence.get(name, []):
            if "batch" in row and row["batch"]["concurrent"]:
                batch = row["batch"]
                batches[batch["id"]].append({"number": batch["request_number"], "observation": row})
        if not batches:
            problems.append({
                "case_name": name, "method": method, "path": path, "reason": "missing_concurrent_batch",
            })
            continue
        before = len(problems)
        for batch_id, requests in sorted(batches.items()):
            failure = _batch_problem(route, requests)
            if failure is not None:
                reason, request_number = failure
                problem: ConcurrentUpdateProblem = {
                    "case_name": name, "method": method, "path": path, "batch_id": batch_id, "reason": reason,
                }
                if request_number is not None:
                    problem["request_number"] = request_number
                problems.append(problem)
        if len(problems) == before:
            verified += 1
    return {"passed": not problems, "required_count": len(names), "verified_count": verified, "problems": problems}
