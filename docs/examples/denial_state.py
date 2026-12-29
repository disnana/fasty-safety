"""Test-only identities from the companion example. Run with NILTEST_MODE=test."""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from niltest import RunResult, case, docs, run_tests, scenario
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import POST, Config, register
from fasty_safety.niltest import (
    AuthorizationOutcome,
    EvidenceCondition,
    authorization_case_name,
    record_authorization_evidence,
)

from docs.examples.niltest_authorization import AdminEndpoint


class CIConfig(Config):
    require_unchanged_on_denial = True


class Publish(AdminEndpoint, method=POST, path="/publish"):
    purpose = "Publish one revision"


@Publish.bind
def publish(request: Request) -> dict[str, int]:
    request.app.state.revision += 1
    return {"revision": request.app.state.revision}


app = FastAPI(openapi_url=None)
app.state.revision = 0
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
register(app, Publish)


def run_cases(application: FastAPI) -> RunResult:
    anonymous = authorization_case_name(Publish, AuthorizationOutcome.ANONYMOUS)
    forbidden = authorization_case_name(Publish, AuthorizationOutcome.FORBIDDEN)
    allowed = authorization_case_name(Publish, AuthorizationOutcome.ALLOWED)
    with TestClient(application, follow_redirects=False) as client:
        @scenario("Only an administrator can publish a revision")
        @docs(
            case(anonymous, given={"actor": "anonymous"}, returns=(401, 0)),
            case(forbidden, given={"actor": "member"}, returns=(403, 0)),
            case(allowed, given={"actor": "admin"}, returns=(200, 1)),
        )
        def check(actor: str) -> tuple[int, int]:
            headers = {} if actor == "anonymous" else {"Authorization": f"Bearer test-{actor}"}
            before = application.state.revision
            response = client.post("/admin/publish", headers=headers)
            delta = application.state.revision - before
            if actor != "admin":
                condition: EvidenceCondition = "anonymous" if actor == "anonymous" else "different_role"
                record_authorization_evidence(
                    anonymous if actor == "anonymous" else forbidden,
                    condition=condition,
                    http_statuses=(response.status_code,),
                    state_unchanged=delta == 0,
                )
            return response.status_code, delta

        return run_tests(check)
