# Runnable examples

[Contents](index.md) · [日本語](../examples.md)

Run these commands from the repository root after [setting up the examples](usage.md#examples-and-development).

## Inspect a registered design

```sh
fasty-safety inspect main:app
fasty-safety audit main:app --json
fasty-safety export main:app --format md --check
```

[main.py](../../main.py) registers three public routes, `/health`, `/ping` and `/status`. Expect `structure_passed=true` and `behavior=not_run`. The last command prints the Markdown design.

## Register a typed POST route

```sh
python -m docs.examples.typed_service
python -m mypy
```

[typed_service.py](../examples/typed_service.py) places the `POST /greetings` declaration next to its `.bind` handler and imports the named models from a [separate file](../examples/typed_models.py). FastAPI reads the request and response models from the function annotations. The example verifies the registered models and status `201`. Mypy checks the handler return type and inspection data.

## Exercise four callers on the admin report

Set `$env:NILTEST_MODE = "test"` in PowerShell or `export NILTEST_MODE=test` in Bash.

```sh
fasty-safety audit docs.examples.niltest_authorization:app --config docs.examples.niltest_authorization:CIConfig --niltest docs.examples.niltest_authorization:run_authorization_cases --json
```

[niltest_authorization.py](../examples/niltest_authorization.py) uses test identities to call `GET /admin/report`. Expect a passing structural audit and four passing NilTest cases.

| Caller | Admin | Read grant | HTTP |
| --- | --- | --- | --- |
| anonymous | — | — | 401 |
| member | ✗ | ✓ | 403 |
| admin_without_permission | ✓ | ✗ | 403 |
| admin | ✓ | ✓ | 200 |

Each authenticated denial satisfies just one condition. Omitting the runner with `CIConfig` gives exit code `1`. [Usage](guards.md) · [How it works](architecture.md) · [Authorization tests](authorization-testing.md)

[Share paths and authentication](recipes.md) · [Check design changes](baseline.md)
