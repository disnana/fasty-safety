import pytest

from fasty_safety import POST, AuthorizationEvent, Endpoint
from fasty_safety._concurrent_evidence import review_concurrent_updates
from fasty_safety.design import endpoint_specs


class Refresh(Endpoint, method=POST, path="/refresh"):
    authorization_cases = ("concurrent refresh",)


def _request(number, status, final):
    return {
        "batch": {"id": 1, "request_number": number, "concurrent": True},
        "http_statuses": (status,),
        "authorization_events": [
            {"method": "POST", "path": "/refresh", "event": event, "sequence": sequence}
            for event, sequence in zip(
                (AuthorizationEvent.AUTHENTICATION_PASSED, AuthorizationEvent.CONDITIONAL_UPDATE_STARTED, final),
                (number, number + 2, number + 4),
                strict=True,
            )
        ],
    }


@pytest.mark.parametrize(
    ("variation", "reason"),
    [
        ("complete", None),
        ("missing", "missing_update_conflict"),
        ("authentication_rejected", "concurrent_authentication_rejected"),
        ("not_overlapping", "invalid_concurrent_event_order"),
        ("separate_batches", "invalid_concurrent_batch"),
        ("wrong_route", "concurrent_route_mismatch"),
        ("repeated_case", "concurrent_case_not_passed"),
        ("not_run", "niltest_not_run"),
    ],
)
def test_concurrent_update_verdict_requires_two_linked_ordered_traces(variation, reason):
    name = Refresh.authorization_cases[0]
    applied = _request(1, 200, AuthorizationEvent.CONDITIONAL_UPDATE_APPLIED)
    rejected = _request(2, 401, AuthorizationEvent.CONDITIONAL_UPDATE_CONFLICT)
    statuses = {name: ["passed"]}
    if variation == "missing":
        rejected["authorization_events"].pop()
    elif variation == "authentication_rejected":
        rejected["authorization_events"][0]["event"] = AuthorizationEvent.AUTHENTICATION_REJECTED
        del rejected["authorization_events"][1:]
    elif variation == "not_overlapping":
        applied["authorization_events"][1]["sequence"] = 2
        rejected["authorization_events"][0]["sequence"] = 3
    elif variation == "separate_batches":
        rejected["batch"]["id"] = 2
    elif variation == "wrong_route":
        rejected["authorization_events"][-1]["path"] = "/other"
    elif variation == "repeated_case":
        statuses[name].append("passed")
    elif variation == "not_run":
        statuses = None

    report = review_concurrent_updates((name,), endpoint_specs(Refresh), statuses, {name: [applied, rejected]})
    assert report["passed"] is (reason is None)
    assert report["required_count"] == 1
    assert report["verified_count"] == (1 if reason is None else 0)
    assert {item["reason"] for item in report["problems"]} == ({reason} if reason else set())
    if variation in ("missing", "authentication_rejected"):
        item, = report["problems"]
        assert item["method"] == "POST" and item["path"] == "/refresh"
        assert item["batch_id"] == 1 and item["request_number"] == 2
