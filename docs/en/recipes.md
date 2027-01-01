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

## Require public purposes and response models

Save the following as `policy.py`.

```python
from fasty_safety import Config


class Review(Config):
    require_public_purpose = True
    require_response_model = True
```

```sh
fasty-safety audit main:app --config policy:Review
```

The bundled app reports `SEC015` on `/ping` and `/status`. Document public access in each class's `purpose`. Missing response models produce `DES003`. [Rule details](architecture.md)

## Share a single route with an AI tool {#ai-review}

Start with `--summary` to obtain the application verdict, finding IDs and locations, and an index of any design changes. Select a route and use `--context` for its details.

The `review_queue` lists one entry per route to investigate. Pass its `method` and `path` to `--context`, and use `reason` and `next_action` to decide what to inspect. For example, `missing_matching_guard_denial` with `verify_guard_denial` points to `guard_review` and `case_evidence` in the route details.

When a route has several reasons, the queue uses the first applicable one in this order. It checks findings, guard evidence, concurrent update evidence, denial state, access changes, pending tests on changed routes, and other design changes. The first five have `high` priority. The rest have `medium` priority. Within a priority, entries sort by HTTP method and route template. Read `application` and `findings` for app-wide problems.

`context.dependency_sources` lists the endpoint design’s dependencies and guards in registration order. Each row gives the declaring class, attribute, and whether the declaration was inherited. In the report example, the endpoint inherits authentication and the role check and declares its own permission check. Use `context.routes[].dependencies` to see FastAPI’s registered dependency tree.

Use `context.locations` to open a definition. `design` identifies the endpoint class, `registered[].handler` identifies the handler, and `registered[].dependencies` locates the registered dependencies, including nested dependencies. Match `registered[].order` with `context.routes[].order` when several routes share the same method and path.

Run the command from your application root. Each location has a `file` relative to that working directory and a one-based `line`. Files outside the working directory, installed dependency packages, and objects with unavailable source coordinates have a `null` location. Locations are available for the routes selected by `--context`.

Use `routes` to select targets even when there are no findings. Each registered HTTP route includes its `method`, `path`, declared `auth`, and `guards`. Filter for `auth == "required"` and a nonempty `guards` list to find routes with declared authorization checks. A route without a declaration has `auth: null`.

```sh
fasty-safety audit docs.examples.niltest_authorization:app --summary
fasty-safety audit docs.examples.niltest_authorization:app --context GET /admin/report
```

This returns JSON with the declaration, handler name, dependencies and suggested denial tests. [Include changes and test results](baseline.md)

Before sharing, review free-text fields such as route descriptions and test names. Give the assistant the JSON for the route you want to review and ask:

> Compare `context.declaration` with `context.routes` and cite the fields you used. Distinguish structural findings, executed tests, and suggested cases. For each additional test, state the caller's access conditions and the expected outcome.

The `application` verdict covers the whole app. An empty `findings` list for the selected route can coexist with other application findings. Treat `case_statuses: null` as untested behavior.

With `--niltest`, inspect `context.case_review` to find gaps in required cases for the selected route.

| Key | Meaning |
| --- | --- |
| `missing` | No result has this case name |
| `repeated` | More than one result has this case name |
| `not_passed` | Exactly one result exists and its status is something other than passed |

`case_review: null` means NilTest results or a route declaration are unavailable. Empty arrays mean the declared required cases have none of the issues above. Read `application` for the whole-app verdict.

`case_evidence` contains observations explicitly recorded by the test author, keyed by required case name. Read `condition`, `http_statuses`, and the optional `state_unchanged` flag to explain what was checked. An absent key means there was no recorded observation or no unique case result to attach it to. [Recording evidence](authorization-testing.md#record-evidence)

`suggestion_review` lists a status and related case names for each suggestion. Only passing required cases with a uniquely matching condition can verify a suggestion.

| Status | Meaning |
| --- | --- |
| `denial_verified` | Matching evidence records HTTP `401` or `403` |
| `request_rejected` | Matching evidence records HTTP `422`. This leaves guard execution unconfirmed |
| `unverified` | No matching denial evidence, or the observed status codes do not match the categories above |
| `ambiguous` | Several suggestions share the same condition, so the evidence cannot select a specific guard |

The match relies on the condition and status codes recorded by the test. To exercise a specific guard, satisfy the other requirements and make sure the request reaches that guard.

When separate cases record an input-level `422` and a guard-level `401` or `403` for the same condition, `denial_verified` lists the guard cases in `case_names` and the `422` cases in `request_rejection_case_names`.

A `401` can occur for an unauthenticated request (`anonymous`), an unresolved actor ID after authentication (`missing_actor`) or an unresolved owner ID (`missing_owner`). Read the test-reported `condition` in `case_evidence`. The HTTP status alone cannot identify the cause.

Each summary finding contains a rule ID, location, and certainty. `niltest.problem_count` counts verification issues such as missing cases, independently of the failed-case count. Use `--json` for full details. A failed audit exits with `1` and still writes JSON.

Repeat `--context` to compare related routes in one run.

```sh
fasty-safety audit main:app --context GET /health --context GET /status
```

Selecting two or more distinct routes produces one shared `application` verdict and a `route_contexts` array in selection order. Each entry contains `context`, `findings`, and `design_changes` when comparing a baseline. Repeated selections appear once. The structural audit and any requested NilTest runner each run once. A route present only in a reviewed baseline can still be selected. An unknown route exits with `2`.

## Find missing state checks {#state-review}

With [state checks enabled](authorization-testing.md#denial-state), read `state_review` in `--json` or `application.state_review` in `--summary` and `--context`. An absent field means the option is off. A failed check sets the overall exit code to 1 even if `behavior` is `passed`. The review covers the whole application. `checked_count` counts verified observations, not cases.

Use each problem's `method`, `path`, `condition` and `case_name` (null for an unmatched suggestion). For `missing_comparison`, add the comparison. For `state_changed`, inspect the write and the snapshot. For `unverified_denial`, verify the case and its HTTP evidence. For `ambiguous_denial`, check for shared case names or multiple matching guards.

## Find missing evidence on a changed route

Run [a baseline comparison](baseline.md) with `--summary` and your NilTest runner. If you see the following task, inspect the missing actor case and add a comparison of the protected state. Look up the route with `--context POST /refresh`.

```json
{
  "method": "POST",
  "path": "/refresh",
  "kind": "changed",
  "fields": ["observed_models"],
  "next_tests": [
    {
      "condition": "missing_actor",
      "case_name": "Ownership guard rejects an unresolved actor without changing the session",
      "reason": "missing_comparison"
    }
  ]
}
```

## Trace dependency inputs

```sh
fasty-safety inspect main:app --compact
```

Follow each integer in `dependencies` to the zero-based `dependency_catalog` in this output. Repeated references preserve each edge. They describe declarations and cannot establish execution counts. Omit `--compact` for nested objects.

Read `input_sources` for direct parameter names and locations (`body`, `query`, `path`, `header`, `cookie`, `request`, `connection`). The report excludes parameter values. Injection of a Request object does not reveal which headers the code reads. Two IDs returned by one dependency may come from different sources. Use [request and state tests](authorization-testing.md) to check the behavior.
