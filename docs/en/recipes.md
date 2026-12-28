# Find a development task

[Contents](index.md) · [日本語](../recipes.md)

Follow [installation](usage.md) once, then run commands from the repository root.

## Inspect an existing FastAPI app

```sh
fasty-safety inspect main:app
fasty-safety audit main:app --lang en
```

Review route order and dependencies. `SEC008` means authentication intent is undefined. `SEC010` means the selected design has no matching route.

[Draft a design](usage.md) · [Look up a finding](features.md)

## Share authentication across admin routes

Declare the common URL, authentication and role once. Each endpoint adds its own requirements. This excerpt comes from the [runnable example](../examples/niltest_authorization.py).

```python
class AdminEndpoint(Endpoint):
    prefix = "/admin"
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role("admin", current_role=current_role)


class AdminReport(AdminEndpoint, method=GET, path="/report"):
    checks = require_permission("report:read", current_permissions=current_permissions)
```

`GET /admin/report` requires both the admin role and the read grant. The subclass adds its check to the inherited role check.

[Restrict access to the owner](guards.md) · [Inheritance](architecture.md) · [Try four callers](examples.md)

## Check that a request returns 403

Set `$env:NILTEST_MODE = "test"` in PowerShell or `export NILTEST_MODE=test` in Bash.

```sh
python -m docs.examples.niltest_authorization
```

Expect four passing cases. Give one caller the grant alone and another the admin role alone to check that each receives a denial.

[Require cases in CI](authorization-testing.md) · [Check state after denial](validation.md)

## Review access changes in a pull request

```sh
fasty-safety export main:app --format md --check
```

Read the review table and structural findings. For automated comparisons in CI or AI tools, see [design changes](baseline.md).
