import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from fasty_safety import POST, Auth, Endpoint, register, require_role
from fasty_safety._audit_target import _guard_index
from fasty_safety._evidence import capture_authorization_evidence
from fasty_safety.design import endpoint_specs
from fasty_safety.niltest import record_authorization_request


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
