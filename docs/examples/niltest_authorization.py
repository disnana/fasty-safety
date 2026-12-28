from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.testclient import TestClient
from niltest import RunResult, case, docs, run_tests, scenario
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import GET, Auth, Endpoint, register
from fasty_safety.niltest import (
    AuthorizationOutcome,
    assert_authorization_coverage,
    authorization_case_name,
)


def authenticate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> str:
    # In-memory identities for this test service.
    identities = {"test-member": "member", "test-admin": "admin"}
    if credentials is None or credentials.credentials not in identities:
        raise HTTPException(401)
    return identities[credentials.credentials]


def verify_admin(role: Annotated[str, Depends(authenticate)]) -> None:
    if role != "admin":
        raise HTTPException(403)


class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = verify_admin


@AdminReport.bind
def report() -> dict[str, str]:
    return {"report": "example"}


app = FastAPI(openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
register(app, AdminReport)


def run_authorization_cases(application: FastAPI) -> RunResult:
    # Launch the test process with NILTEST_MODE=test.
    with TestClient(application, follow_redirects=False) as client:
        @scenario("Report access")
        @docs(
            case(authorization_case_name(AdminReport, AuthorizationOutcome.ANONYMOUS),
                 given={"actor": "anonymous"}, returns=401),
            case(authorization_case_name(AdminReport, AuthorizationOutcome.FORBIDDEN),
                 given={"actor": "member"}, returns=403),
            case(authorization_case_name(AdminReport, AuthorizationOutcome.ALLOWED),
                 given={"actor": "admin"}, returns=200),
        )
        def report_status(actor: str) -> int:
            headers = {} if actor == "anonymous" else {"Authorization": f"Bearer test-{actor}"}
            return client.get("/admin/report", headers=headers).status_code

        return run_tests(report_status)


if __name__ == "__main__":
    result = run_authorization_cases(app)
    assert_authorization_coverage(app, design=AdminReport, result=result)
    print(f"{result.passed} authorization cases passed")
