# Authorization tests

[Contents](index.md) · [日本語](../authorization-testing.md)

Use NilTest to verify real HTTP requests and fail CI when a required authorization case is missing or fails.

```sh
python -m pip install -e ".[test]"
```

Set `NILTEST_MODE=test` in the shell. In Bash, use `export NILTEST_MODE=test`. In PowerShell, use `$env:NILTEST_MODE = "test"`.

[Sample commands and expected results](examples.md) · [How decisions work](architecture.md)

## Run in the console or with pytest

The [runnable example](../examples/niltest_authorization.py) sends requests to the same protected route as an anonymous user, a regular user, and administrators with and without the required permission. The runner accepts a FastAPI app and returns a `niltest.RunResult`.

```sh
fasty-safety audit docs.examples.niltest_authorization:app --niltest docs.examples.niltest_authorization:run_authorization_cases --json
python -m pytest --fasty-safety-app docs.examples.niltest_authorization:app --fasty-safety-niltest docs.examples.niltest_authorization:run_authorization_cases
```

Both commands use the design recorded by `register()`. An explicit design can be supplied through `--design` or `--fasty-safety-design`. The report shows structural auditing and behavior tests on separate lines. JSON uses `structure_passed` for the audit result and `behavior` for `passed`, `failed`, or `not_run`. The `niltest` section gives case counts and missing case details. The pytest plugin adds one audit item to the suite. Use `-rP` to display the report when that item passes.

### Require behavior tests in CI

```python
from fasty_safety import Config


class CIConfig(Config):
    require_behavior_tests = True
```

Select this class with `--config module:CIConfig` for the audit command or `--fasty-safety-config module:CIConfig` for pytest. Omitting the NilTest runner fails the command or audit item even when the structural audit passes. JSON reports `"behavior_required": true` and `"behavior": "not_run"`. This setting applies to CLI audits and the pytest audit item. Startup protection and design export check structure.

## Declare the cases that CI must see

Every protected route needs anonymous and allowed cases. A route with authorization checks also needs a forbidden case. Add application-specific case names directly to the endpoint.

```python
class Logout(SessionEndpoint, method=POST, path="/logout"):
    authorization_cases = ("logout revokes both access and refresh",)
```

Use this name in the corresponding NilTest case. Required names also apply to subclasses. `assert_authorization_coverage(app, result=result)` can run the same coverage check directly in an existing Python test.

The coverage check requires each declared case to run exactly once and the NilTest run to succeed. The cases should send real requests and verify relevant responses or state changes. For example, a denied refresh should leave the valid account's credential usable. The percentage measures the declared cases and their expectations.

[See the trial application checks](validation.md)

[Share paths and authentication](recipes.md) · [Check design changes](baseline.md)

## Find denial test ideas

Run `fasty-safety export docs.examples.niltest_authorization:app --format md` for a checklist or read each route's `suggested_cases` in JSON. Standard guards suggest a different role, missing permission, different owner, missing owner ID or missing authenticated actor ID. Vary one condition while satisfying the others. To enforce a suggestion, implement a request test and add its name to `authorization_cases`.

For `require_owner`, send valid input with valid credentials. Make only the `actor_id` resolver return `None` for one test request. Keep the owner ID available and verify that the resolver ran, the request was denied and stored state stayed unchanged. Restore the resolver and verify that the same credentials still work. Record the denial with `record_authorization_evidence` using `condition="missing_actor"`. An unauthenticated request (`anonymous`) and a missing owner ID (`missing_owner`) cover separate conditions.

## Record evidence for JSON consumers {#record-evidence}

Inside a NilTest case, record the observed status and the result of a state comparison performed by the test.

```python
from fasty_safety.niltest import record_authorization_evidence

record_authorization_evidence(
    refresh_forbidden_case,
    condition="different_owner",
    http_statuses=(response.status_code,),
    state_unchanged=(before == after),
)
```

Keep checking these values against NilTest expectations. `audit --context ... --niltest ...` attaches the observation to a required case with exactly one result. The recorder accepts a fixed condition, HTTP status codes, and an optional boolean. It does not collect inputs, response bodies, headers, or database contents. Keep credentials out of case names and design descriptions. Read `case_statuses` for the case verdict.

## Require unchanged state after denial {#denial-state}

```python
from fasty_safety import Config


class CIConfig(Config):
    require_unchanged_on_denial = True
```

Use this opt-in setting with the CLI or pytest config above. It requires a NilTest runner. Capture an immutable snapshot of protected data before each request and read it again after pending writes complete. Pass the comparison to `state_unchanged` as shown above. Choose the fields that must stay unchanged, excluding expected changes such as audit log entries.

- Provide separate 401/403 evidence for required `anonymous` and `forbidden` cases and every standard guard suggestion. Use the specific condition for standard guards and `forbidden` for a custom denial.
- Every recorded denial (401, 403 or 422) in a required case needs its own comparison. A 422 cannot establish guard denial. A concurrent observation including a successful write is excluded.
- A custom case without evidence does not identify itself as a denial. Record it explicitly. The runner supplies the comparison and chooses the data. The audit does not inspect the database.

Read [the JSON verdict](recipes.md#state-review) or [the trial app results](validation.md).

Run the [revision example](../examples/denial_state.py) from the repository root with `NILTEST_MODE=test`. Only the admin can increment the revision. Expect three passing cases and `state_review.checked_count` of 2.

```sh
fasty-safety audit docs.examples.denial_state:app --config docs.examples.denial_state:CIConfig --niltest docs.examples.denial_state:run_cases --json
```

### Verify denials by guard condition

Pass a function that sends one TestClient request to `record_authorization_request()` along with the condition the NilTest case is exercising. The helper captures the response status and any standard guard denial. It returns the original response so the case can assert its expected behavior.

```python
from fasty_safety.niltest import record_authorization_request

response = record_authorization_request(
    case_name,
    lambda: client.get("/admin/report", headers=member_headers),
    condition="different_role",
    snapshot=read_grants,
)
return response.status_code
```

An optional `snapshot` function reads an immutable value before and after the request. The evidence stores the boolean comparison result. Use `TestClient(..., follow_redirects=False)` for these cases. A redirected response or a response whose method or path differs from the observed request cannot supply guard evidence. Existing tests that aggregate several requests can still use `record_authorization_evidence()`.

Read `context.guard_review` in the JSON from `audit --niltest module:runner --context GET /admin/report`. The route-scoped `condition_id` combines the guard position and scenario, for example `check-1/different_role`. Join `dependency_sources[].guard_id` to find the declaration and entries in `case_evidence` to see observed guard decisions. Compare IDs with the method, route template, and current declaration because changing the order of the checks can change their IDs.

`denial_verified` requires a uniquely passing NilTest case, a standard guard denial for the same route and condition, and a matching 401 or 403. A 422, an untraced 401 or 403, or a failure before the guard leaves the condition `unverified`. The JSON omits credentials and concrete request URLs. To require evidence for each condition in CI, enable the option in an audit configuration.

```python
from fasty_safety import Config

class CIConfig(Config):
    require_guard_evidence = True
```

```sh
fasty-safety audit main:app --config policy:CIConfig --niltest tests.auth:run_cases --json
```

Use the same configuration with `--fasty-safety-config policy:CIConfig` in pytest. The audit fails if a required standard guard condition lacks matching denial evidence, even when every NilTest case passes. Route selection with `--context` limits the displayed details. The verdict covers the entire application. Enable `require_unchanged_on_denial` as well to check state separately.

The `guard_evidence_review` object in `--json` reports required and verified counts and lists unverified route and condition IDs. In `--summary` and `--context`, read `application.guard_evidence_review`. A failed audit lists `guard_evidence_failed` in `reasons`. Each condition problem has a reason of `missing_matching_guard_denial` or `niltest_not_run`. A review with no available endpoint design reports `missing_design`.

The option is off by default. A design without standard guard conditions has zero requirements under this option. Use separate tests to verify custom guards and authentication functions.

### Keep observations separate across requests

Use `record_authorization_requests()` when one NilTest case sends several requests. Each callback sends one request. Callbacks run in sequence by default. Set `concurrent=True` to use a thread pool.

```python
from fasty_safety.niltest import record_authorization_requests

def refresh_once():
    return client.post("/refresh", json=old_credentials)

responses = record_authorization_requests(
    case_name, (refresh_once, refresh_once), condition="concurrent", concurrent=True,
)
return tuple(sorted(response.status_code for response in responses))
```

Responses and evidence follow submission order regardless of completion order. Each record in `case_evidence[case_name]` holds the status and guard decisions for one request. `batch.id` identifies the batch within the case, and `batch.request_number` numbers requests within that batch starting at 1. If a callback raises, the batch contributes no evidence.

For example, expect one 200 and one 401 when issuing two refresh requests with the same old credential. The separate records identify which request received the 401. An empty `guard_decisions` list means no standard guard denial was observed. A successful concurrent request can change the same state, so the state review excludes denials from concurrent batches. Compare state in a separate isolated request.

### Tell two 401 responses apart by stage

To trace application-specific authentication or conditional writes, call `record_authorization_event(request, event)` in the branch that actually ran. `AuthorizationEvent` offers fixed values for authentication success or rejection and conditional write start, success, or conflict. For example, record that a conditional update matched zero rows in the corresponding branch.

```python
from fasty_safety import AuthorizationEvent, record_authorization_event

if updated_rows == 0:
    record_authorization_event(request, AuthorizationEvent.CONDITIONAL_UPDATE_CONFLICT)
    raise invalid_refresh_credentials()
```

Requests observed with `record_authorization_request()` or `record_authorization_requests()` include recorded `authorization_events` in their corresponding `case_evidence` row. Events appear in the order they occurred and contain the HTTP method, route template, and fixed event name. Concurrent batches also include a `sequence` value shared across requests to show the order of events. The API leaves ordinary HTTP responses as they are. Use the event recorded by the application to identify the stage of a 401.

The local `/refresh` test holds two requests with the same old credential at the ownership check after authentication. NilTest checks that both authenticated and the writes returned one 200 and one 401. Both concurrent responses carry `authentication_passed` and `conditional_update_started`. The 200 then records `conditional_update_applied`, while the concurrent 401 records `conditional_update_conflict`. A later retry using the old credential records `authentication_rejected`.

### Require concurrent update evidence in CI

List the required NilTest case names in `require_concurrent_update_evidence` and declare each case under its endpoint’s `authorization_cases`. The setting defaults to an empty sequence. The CLI and pytest audit enforce the configured cases.

```python
from fasty_safety import Config

class CIConfig(Config):
    require_concurrent_update_evidence = ("Concurrent refresh accepts the previous credential only once",)
```

Each case must pass exactly once and supply two requests from the same concurrent batch. Each request must record authentication success, conditional update start, and the update result. The batch’s `sequence` values establish that both authentications passed before either update started. The review expects one 2xx with `conditional_update_applied` and one 401 with `conditional_update_conflict`. If a case records several concurrent batches, the review checks each one.

The audit JSON reports the verdict, counts, unresolved cases, and reasons in `concurrent_update_review`. In `--summary` and `--context`, find it under `application`. A missing conflict event reports `missing_update_conflict`, and an authentication rejection reports `concurrent_authentication_rejected`. A failed review adds `concurrent_update_evidence_failed` to `reasons`. Credentials stay out of the evidence. Set up requests with the same credential in the NilTest case inputs.
