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

## Follow annotated models (0.5 development)

Keep the body and return type on the handler when you do not need a separate declaration. New exports keep FastAPI's registered types in `observed_models` for each method and path. An empty list means no matching FastAPI route. The CLI reports model name changes in `design_changes[].model_changes`, including generic arguments such as the item type of a list. This comparison does not inspect fields inside an unchanged class. Older baselines still compare declarations. Review a fresh export to start tracking registered models.
