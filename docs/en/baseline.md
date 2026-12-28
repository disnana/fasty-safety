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
