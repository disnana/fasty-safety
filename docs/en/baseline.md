# Review design changes in CI

[Contents](index.md) · [日本語](../baseline.md)

## Save a reviewed design once

```sh
fasty-safety export main:app --format json --check --output reviewed.json
```

After a successful export and review, commit this file. Regenerating it on every run hides changes. Export to a new filename and review the diff before replacing the baseline.

## Compare using the CLI or pytest

```sh
fasty-safety audit main:app --baseline reviewed.json --json
python -m pytest --fasty-safety-app main:app --fasty-safety-baseline reviewed.json
```

An unchanged design yields an empty `design_changes` array. Additions, removals and changes fail the overall result even when structure passes. CLI exit codes are 1 for drift and 2 for read errors or unsupported schemas.

## Read results in CI and AI tools

Example JSON excerpt after changing the report guard.

```json
{
  "passed": false,
  "structure_passed": true,
  "behavior": "not_run",
  "design_changes": [
    {"method": "GET", "path": "/admin/report", "kind": "changed", "fields": ["checks"]}
  ]
}
```

Locate each endpoint by `method` and `path`, then compare the listed `fields` in the two exports. Kinds are `added`, `removed` and `changed`. Endpoint order and audit messages are excluded. Description text, callable names and dependency order count as changes. Use [NilTest](authorization-testing.md) to check behavior inside functions.

## Combine impact and test results

When authentication, checks, dependencies or required cases change on an existing route, `--baseline` includes `before` and `after` for each affected field under `access_changes`. Shared base changes appear on every affected route.

[Set up NilTest](authorization-testing.md) and run these commands with the reviewed sample.

```sh
fasty-safety export docs.examples.niltest_authorization:app --format json --output report.json --check
fasty-safety audit docs.examples.niltest_authorization:app --context GET /admin/report --baseline report.json --niltest docs.examples.niltest_authorization:run_authorization_cases
```

Pass the declared method and path to `--context`. Quote templates such as `'/posts/{post_id}'`. The exit code and `application` cover the whole app. The route details are in `context`, `findings` and `design_changes`. Run with `--json` alone to investigate issues elsewhere.

`case_statuses` is null before a run. For a declared route it lists each required name and its statuses. An empty array means no matching execution. Inputs and response bodies are omitted.

## Upgrade from 0.5 to 0.6

Version 0.6.0 reads schema v1 baselines exported by 0.5.0. Review actual design changes before replacing your baseline. Existing CLI options, calls to `record_authorization_evidence()`, and default audit verdicts continue to work.

Machine readers should read the fields they know and accept new fields. Summaries add `review_queue`. Route details add `dependency_sources`, `locations`, and `guard_review`. Evidence from the new request recording APIs may include `batch` and `authorization_events`. Unavailable source positions are `null`. Guard IDs are scoped to the route.

To require evidence in CI, first configure a NilTest runner that records actual requests, then enable `require_guard_evidence` or `require_concurrent_update_evidence`. See [Authorization testing](authorization-testing.md) for the setup.

## Upgrade from 0.4 to 0.5

Schema v1 now puts one endpoint on each line for easier diffs. Whitespace does not affect comparisons. You can keep a handler's body and return types in its signature. Declare `request` and `response` separately when you need an independent contract.

1. Run the old baseline first. A 0.4 file still checks the original declaration fields.
2. Export to a new file with `fasty-safety export main:app --format json --check --output candidate.json`. Review the registered types and fields before replacing your baseline. Upgrade the CI reader before changing the file.
3. Run `fasty-safety audit main:app --baseline candidate.json --summary`. An entry with `observed_models` in `fields` identifies a change in the registered contract. Read the differences in `model_delta`. Use `--context POST /users --verbose` instead of `--summary` to include full `model_changes`.

For each endpoint, `observed_models` lists matching FastAPI routes. An empty list means no route matched. `request_fields` and `response_fields` describe nested Pydantic models by field name and type. Inputs include requiredness and direct Pydantic `min_length` and `max_length` constraints. Outputs include computed fields and omit fields marked `exclude=True`. Simple string aliases are supported. Default values, examples and Literal values are omitted. Review names before sharing a report.

These are model declarations. Custom serializers, route-level include/exclude filters, complex aliases, other constraints and actual response contents require separate checks. A field order change can also produce a diff.

### Choose the next test

With `--baseline`, read `design_changes[].next_tests` in a summary, full report or route context. It lists missing, repeated, non-passing or unexecuted required cases for added and changed routes. Supply `--niltest` to see unmatched guard suggestions. Enable [state checks](authorization-testing.md#denial-state) to find missing state comparisons. Each task provides a reason and, where available, the case name and condition. A missing task list means no outstanding work was identified by these checks. It does not certify test coverage. Removed routes and description-only edits do not generate tasks. Baseline changes still fail CI until reviewed.

### Why did the audit fail?

On failure read `reasons` in `--json` or `application.reasons` in summaries and contexts. It lists `structure_failed`, `design_changed`, `behavior_failed`, `behavior_not_run` (runner required) and/or `state_review_failed`. An optional runner that did not run contributes no failure. An export's `audit.passed` and `audit.structure_passed` both refer to structure. Export does not run NilTest and reports `audit.behavior = "not_run"`.

When only the name changes, `fields_equal: true` compares the recorded fields, not custom validation behavior. A null limit represents an unrecorded constraint. The first review after upgrading may surface a limit that was already present.
