# Runnable examples

[Contents](index.md) · [日本語](../examples.md)

Use the [end-to-end walkthrough](walkthrough.md) to try a declaration, real request tests, and the CI audit with the published release. Run the individual examples on this page from the repository root after [setting them up](usage.md#examples-and-development).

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

The [end-to-end walkthrough](walkthrough.md) calls the same report as four callers. It shows how recording guard evidence passes the CI audit and how the JSON identifies which conditions lack evidence.

[Share paths and authentication](recipes.md) · [Check design changes](baseline.md)
