from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.testclient import TestClient
from niltest import RunResult, case, docs, run_tests, scenario
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import GET, Auth, Config, Endpoint, register, require_permission, require_role
from fasty_safety.niltest import (
    AuthorizationOutcome,
    assert_authorization_coverage,
    authorization_case_name,
    observe_authorization_request,
    record_authorization_evidence,
)

REPORT_REQUIRES_PERMISSION = "Administrator without report:read is denied"


def authenticate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> str:
    # In-memory identities for this test service.
    identities = {
        "test-member": "member", "test-admin": "admin", "test-admin_without_permission": "admin_without_permission",
    }
    if credentials is None or credentials.credentials not in identities:
        raise HTTPException(401)
    return identities[credentials.credentials]


Principal = Annotated[str, Depends(authenticate)]


def current_role(principal: Principal) -> str:
    return "admin" if principal in ("admin", "admin_without_permission") else "member"


def current_permissions(principal: Principal) -> frozenset[str]:
    # Give the member the grant to exercise the role check independently.
    return frozenset({"report:read"}) if principal in ("member", "admin") else frozenset()


class CIConfig(Config):
    require_response_model = True
    require_public_purpose = True
    require_behavior_tests = True
    strict_ignores = True


class GuardEvidenceConfig(CIConfig):
    require_guard_evidence = True


class AdminEndpoint(Endpoint):
    prefix = "/admin"
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role("admin", current_role=current_role)


class AdminReport(AdminEndpoint, method=GET, path="/report"):
    checks = require_permission("report:read", current_permissions=current_permissions)
    authorization_cases = (REPORT_REQUIRES_PERMISSION,)


@AdminReport.bind
def report() -> dict[str, str]:
    return {"report": "example"}


app = FastAPI(openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
register(app, AdminReport)


def run_authorization_cases(application: FastAPI) -> RunResult:
    return _run_cases(application, observe_guards=False)


def run_guard_evidence(application: FastAPI) -> RunResult:
    return _run_cases(application, observe_guards=True)


def _run_cases(application: FastAPI, *, observe_guards: bool) -> RunResult:
    # Launch the test process with NILTEST_MODE=test.
    with TestClient(application, follow_redirects=False) as client:
        @scenario("Report access")
        @docs(
            case(authorization_case_name(AdminReport, AuthorizationOutcome.ANONYMOUS),
                 given={"actor": "anonymous"}, returns=401),
            case(authorization_case_name(AdminReport, AuthorizationOutcome.FORBIDDEN),
                 given={"actor": "member"}, returns=403),
            case(REPORT_REQUIRES_PERMISSION, given={"actor": "admin_without_permission"}, returns=403),
            case(authorization_case_name(AdminReport, AuthorizationOutcome.ALLOWED),
                 given={"actor": "admin"}, returns=200),
        )
        def report_status(actor: str) -> int:
            headers = {} if actor == "anonymous" else {"Authorization": f"Bearer test-{actor}"}
            with observe_authorization_request() as trace:
                response = client.get("/admin/report", headers=headers)
            if observe_guards and actor == "member":
                record_authorization_evidence(
                    authorization_case_name(AdminReport, AuthorizationOutcome.FORBIDDEN),
                    condition="different_role", http_statuses=(response.status_code,), guard_trace=trace,
                )
            if observe_guards and actor == "admin_without_permission":
                record_authorization_evidence(
                    REPORT_REQUIRES_PERMISSION,
                    condition="missing_permission", http_statuses=(response.status_code,), guard_trace=trace,
                )
            return response.status_code

        return run_tests(report_status)


if __name__ == "__main__":
    result = run_authorization_cases(app)
    assert_authorization_coverage(app, result=result)
    print(f"{result.passed} authorization cases passed")
