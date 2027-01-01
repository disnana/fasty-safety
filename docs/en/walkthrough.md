# Walk through an authorization audit

[Contents](index.md) · [日本語](../walkthrough.md)

Use one admin report endpoint to follow an access rule from its declaration through real HTTP requests and a CI failure. The endpoint requires **both the admin role and the report read permission**.

## Set up the example

Install 0.6.0 and the test dependencies in a Python 3.11 or newer virtual environment.

```sh
python -m pip install "fasty-safety[niltest]==0.6.0" httpx httpx2
```

Save the example from 0.6.0 as `demo.py` in a new working directory and run the commands below from that directory. The example uses test identities and in-memory data. [Read the complete example](https://github.com/disnana/fasty-safety/blob/v0.6.0/docs/examples/niltest_authorization.py) · [Open the Python file](https://raw.githubusercontent.com/disnana/fasty-safety/v0.6.0/docs/examples/niltest_authorization.py)

In PowerShell

```powershell
$env:NILTEST_MODE = "test"
```

In Bash

```bash
export NILTEST_MODE=test
```

## Read the route declaration

`AdminEndpoint` provides authentication and the admin role check. `AdminReport` adds the report read permission. This excerpt is from `demo.py`.

```python
class AdminEndpoint(Endpoint):
    prefix = "/admin"
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role("admin", current_role=current_role)


class AdminReport(AdminEndpoint, method=GET, path="/report"):
    checks = require_permission(
        "report:read", current_permissions=current_permissions,
    )
    authorization_cases = (REPORT_REQUIRES_PERMISSION,)


@AdminReport.bind
def report() -> dict[str, str]:
    return {"report": "example"}
```

`register()` registers the declaration as `GET /admin/report`. Inspect the registered dependencies in a terminal or render the design as Markdown.

```sh
fasty-safety inspect demo:app --text --lang en
fasty-safety export demo:app --format md --lang en
```

## Send real requests as four callers

`GuardEvidenceConfig` requires evidence of standard guard denials. `run_guard_evidence` runs real requests and records which guard denied each one.

```sh
fasty-safety audit demo:app --config demo:GuardEvidenceConfig --niltest demo:run_guard_evidence
```

| Caller | Admin | Read permission | Expected HTTP status |
| --- | --- | --- | --- |
| Unauthenticated | — | — | 401 |
| Member | No | Yes | 403 |
| Admin without read permission | Yes | No | 403 |
| Admin with read permission | Yes | Yes | 200 |

The structural audit passes, all four NilTest cases pass, and **two of two required guard conditions have evidence**. Each authenticated denial satisfies the other condition.

## Watch the CI check catch missing evidence

Switch to `run_authorization_cases`, which runs the same four tests without recording guard evidence.

```sh
fasty-safety audit demo:app --config demo:GuardEvidenceConfig --niltest demo:run_authorization_cases --summary
```

All four NilTest cases pass, and the audit exits with code **1**. Follow these fields in the report.

1. `application.behavior` says `passed`. `application.reasons` includes `guard_evidence_failed`.
2. `application.guard_evidence_review.problems` lists the unverified role and permission conditions.
3. Use the method and path in `review_queue` with `fasty-safety audit demo:app --context GET /admin/report` to see declarations and registered routes. Pass the same configuration and NilTest runner to include the observed results in the route details.

Switch back to `run_guard_evidence` to get exit code **0**.

## Where to go next

- Save a reviewed design and check changes to routes and permissions. [Baselines](baseline.md)
- Verify ownership and unchanged state after denial, or integrate the audit with pytest. [Authorization testing](authorization-testing.md)
- Look up audit rules and what each rule can verify. [Features and rule IDs](features.md) · [How it works](architecture.md)
