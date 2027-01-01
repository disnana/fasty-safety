from contextvars import copy_context
import json
from threading import Event

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel

from docs.examples.niltest_authorization import AdminReport, app as report_app
from fasty_safety import POST, Auth, AuthorizationEvent, Endpoint, record_authorization_event, register, require_role
from fasty_safety._audit_target import _guard_index
from fasty_safety._evidence import capture_authorization_evidence
from fasty_safety.design import endpoint_specs
from fasty_safety.niltest import record_authorization_evidence, record_authorization_request, record_authorization_requests


def test_observed_request_uses_real_status_and_guard_and_preserves_response():
    class Input(BaseModel):
        note: str

    def current_role(body: Input) -> str:
        return "member"

    class Update(Endpoint, method=POST, path="/items/{item_id}"):
        auth = Auth.REQUIRED
        dependencies = current_role
        checks = require_role("admin", current_role=current_role)

        @staticmethod
        def handler(item_id: int) -> None:
            raise AssertionError("A denied or invalid request must not reach the handler")

    app = FastAPI()
    register(app, Update)

    @app.post("/other")
    def other() -> None:
        raise HTTPException(403)

    private = "private-snapshot-and-input"
    with TestClient(app, follow_redirects=False) as client, capture_authorization_evidence(
        app, _guard_index(endpoint_specs(Update)),
    ) as evidence:
        invalid = record_authorization_request(
            "invalid", lambda: client.post("/items/42", json={}),
            condition="different_role", snapshot=lambda: private,
        )
        denied = record_authorization_request(
            "denied", lambda: client.post("/items/42", json={"note": private}),
            condition="different_role", snapshot=lambda: private,
        )

        def mismatched_response():
            client.post("/items/42", json={"note": private})
            return client.post("/other")

        record_authorization_request("mismatched", mismatched_response, condition="different_role")

        def interrupted():
            client.post("/items/42", json={"note": private})
            raise RuntimeError("Test interrupted before response was returned")

        with pytest.raises(RuntimeError, match="Test interrupted"):
            record_authorization_request("interrupted", interrupted, condition="different_role")

    assert invalid.status_code == 422 and denied.status_code == 403
    assert denied.request.url.path == "/items/42"
    assert evidence["invalid"] == [{
        "condition": "different_role", "http_statuses": (422,), "state_unchanged": True,
        "guard_decisions": [],
    }]
    assert evidence["denied"] == [{
        "condition": "different_role", "http_statuses": (403,), "state_unchanged": True,
        "guard_decisions": [{
            "method": "POST", "path": "/items/{item_id}", "guard_id": "check-1",
            "condition": "different_role", "condition_id": "check-1/different_role", "status_code": 403,
        }],
    }]
    assert evidence["mismatched"][0]["guard_decisions"] == []
    assert "interrupted" not in evidence
    assert private not in json.dumps(evidence)
    assert "/items/42" not in json.dumps(evidence)


def test_concurrent_evidence_keeps_request_order_and_separates_batches():
    denied_finished = Event()
    with TestClient(report_app, follow_redirects=False) as client, capture_authorization_evidence(
        report_app, _guard_index(endpoint_specs(AdminReport)),
    ) as evidence:
        def allowed():
            assert denied_finished.wait(5)
            return client.get("/admin/report", headers={"Authorization": "Bearer test-admin"})

        def denied():
            response = client.get("/admin/report", headers={"Authorization": "Bearer test-member"})
            denied_finished.set()
            return response

        def interrupted():
            denied()
            raise RuntimeError("interrupted request")

        with pytest.raises(RuntimeError, match="interrupted request"):
            record_authorization_requests("report", (allowed, interrupted), condition="concurrent", concurrent=True)
        assert "report" not in evidence

        denied_finished.clear()
        responses = record_authorization_requests(
            "report", (allowed, denied), condition="concurrent", concurrent=True,
        )
        assert [response.status_code for response in responses] == [200, 403]

        record_authorization_requests("report", (denied, allowed), condition="different_role")
        late = copy_context()

    rows = evidence["report"]
    assert [row["batch"] for row in rows] == [
        {"id": 1, "request_number": 1, "concurrent": True},
        {"id": 1, "request_number": 2, "concurrent": True},
        {"id": 2, "request_number": 1, "concurrent": False},
        {"id": 2, "request_number": 2, "concurrent": False},
    ]
    assert [row["http_statuses"] for row in rows] == [(200,), (403,), (403,), (200,)]
    assert [len(row["guard_decisions"]) for row in rows] == [0, 1, 1, 0]
    assert rows[1]["guard_decisions"][0]["condition_id"] == "check-1/different_role"
    assert not any("state_unchanged" in row for row in rows)
    late.run(record_authorization_evidence, "late", condition="concurrent", http_statuses=(403,))
    assert "late" not in evidence


def test_same_http_status_can_have_distinct_application_events():
    app = FastAPI()

    @app.post("/items/{item_id}")
    def update(request: Request, item_id: str, authenticated: bool) -> None:
        if not authenticated:
            record_authorization_event(request, AuthorizationEvent.AUTHENTICATION_REJECTED)
            raise HTTPException(401)
        record_authorization_event(request, AuthorizationEvent.AUTHENTICATION_PASSED)
        record_authorization_event(request, AuthorizationEvent.CONDITIONAL_UPDATE_CONFLICT)
        raise HTTPException(401)

    with TestClient(app, follow_redirects=False) as client, capture_authorization_evidence(app, {}) as evidence:
        responses = record_authorization_requests(
            "distinct denials",
            (
                lambda: client.post("/items/private-id", params={"authenticated": "false"}),
                lambda: client.post("/items/private-id", params={"authenticated": "true"}),
            ),
            condition="concurrent", concurrent=True,
        )
    assert [response.status_code for response in responses] == [401, 401]
    first, second = evidence["distinct denials"]
    assert [event["event"] for event in first["authorization_events"]] == ["authentication_rejected"]
    assert [event["event"] for event in second["authorization_events"]] == [
        "authentication_passed", "conditional_update_conflict",
    ]
    for observation in (first, second):
        assert observation["guard_decisions"] == []
        assert all(
            event["method"] == "POST" and event["path"] == "/items/{item_id}"
            for event in observation["authorization_events"]
        )
    assert "private-id" not in json.dumps(evidence)
