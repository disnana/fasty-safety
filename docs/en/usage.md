# Usage

[Contents](index.md) · [日本語](../usage.md)

To try an admin route with the published release, start with the [end-to-end walkthrough](walkthrough.md).

## Installation

Use a Python 3.11+ virtual environment. We recommend the [stable PyPI release](https://pypi.org/project/fasty-safety/) for most projects. Version 0.6.0 requires `fastapi>=0.121,<1` and `pydantic>=2.9,<3`.

```sh
python -m pip install fasty-safety
```

For both NilTest and pytest integration, use the extras.

```sh
python -m pip install "fasty-safety[niltest,pytest]"
```

### Development version from GitHub

Install from Git to try changes on the main branch. Replace `main` with a reviewed commit SHA for reproducible CI builds.

```sh
python -m pip install "git+https://github.com/disnana/fasty-safety.git@main"
```

### Examples and development

The [runnable examples](examples.md) require a repository checkout. See the [contributing guide](https://github.com/disnana/fasty-safety/blob/main/CONTRIBUTING.md) and [private security reporting instructions](https://github.com/disnana/fasty-safety/security/policy).

```sh
git clone https://github.com/disnana/fasty-safety.git
cd fasty-safety
python -m pip install -e ".[test]"
python -m pytest
python -m mypy
```

## Inspect, audit, or export an existing app

Use `--text` to trace inputs and nested dependencies in a terminal. The language follows the OS unless you pass `--lang en` or `--lang ja`. The tree shows declarations. It cannot tell you invocation counts or authorization outcomes.

```sh
fasty-safety inspect main:app --text --lang en
fasty-safety audit main:app --lang en
fasty-safety export main:app --format md --lang en
```

Use Markdown for sharing and JSON for [baseline checks](baseline.md). The following `inspect` command uses the default JSON output.

```sh
fasty-safety inspect main:app
fasty-safety audit main:app
fasty-safety audit main:app --lang en --json
fasty-safety export main:app --output design.py
fasty-safety audit main:app --design design
```

The last command reports `SEC008` and exits with code `1` until you review the draft and declare authentication.

`main:app` is the bundled example. Importing an app runs its top-level Python code, so point the CLI at a trusted module. Exit codes are `0` for success, `1` for findings or failed tests, and `2` for command or import errors.

`export` drafts an importable design file, retains observed dependencies and model names as comments, and leaves authentication at `Auth.UNDEFINED` for review. It refuses to overwrite an existing file. In Python, use `inspect(app)`, `audit(app)`, or `export_design(app, output="design.py")`.

### Document the current design

```sh
fasty-safety export main:app --format md --output design.md
fasty-safety export main:app --format json --output design.json
```

Markdown includes route details and review checkboxes for uncertain authentication, unmapped authorization, and required NilTest cases. JSON includes the corresponding design data and a `schema_version` field. Both use the design recorded by `register()`. Add `--design design` to select another design. In Python, use `export_design(app, format="md")`.

The checkboxes are for reviewers. Run the [authorization tests](authorization-testing.md) to see executed cases and their results.

Export text follows the OS language by default. Use `--lang ja` or `--lang en` to override it. Exports include structural audit results. With `--check`, the command writes its output and exits with status `1` when findings are present. Use `--no-audit` to omit structural audit results. Run `audit --niltest` for real request tests.

## Declare and register a route

```python
from fastapi import FastAPI
from fasty_safety import GET, Auth, Endpoint, audit, register


class Health(Endpoint, method=GET, path="/health"):
    auth = Auth.PUBLIC


@Health.bind
def health() -> dict[str, str]:
    return {"status": "ok"}


app = FastAPI()
register(app, Health)
report = audit(app)
```

`register()` accepts an endpoint class, an iterable of endpoint classes, or a design module. `audit(app)` and `protect(app)` reuse the registered design. Supply `design=` or `--design` when checking a separate design against existing FastAPI decorators.

Use `Auth.REQUIRED` and an authentication dependency on protected routes. Put shared access rules on a base class. Inherited dependencies and checks continue to apply to subclasses. Use `checks` for additional rejecting dependencies. When you declare `roles`, `plans`, or `permissions`, attach the corresponding rejecting dependencies with `Authorization`.

See [authorization guards](guards.md) for roles, permissions and ownership, and [examples](examples.md) to run them. For IDE completion and mypy, prefer class keywords over a dynamic base such as `GET("/health")`.

With `class Health(Endpoint, method=GET, path="/health"):`, the HTTP method and path are visible on the class line. Keep access rules such as `auth` and `checks` near the top of the body so readers can find them quickly.

Start auditing existing apps with their FastAPI decorators and type annotations in place. When a route needs an independent contract, setting `request` in its declaration lets fasty-safety compare it with the handler's input type.

### Keep the policy and handler together

Put the endpoint declaration and its `.bind` handler in the same feature module. Import named Pydantic models from a separate file so readers can follow the HTTP method, path, access policy, and handler in order, then jump from a type annotation to its model definition.

```python
class Greeting(Endpoint, method=POST, path="/greetings"):
    auth = Auth.PUBLIC
    purpose = "Create a personalized greeting"
    status_code = HTTPStatus.CREATED


@Greeting.bind
def greet(body: GreetingRequest) -> GreetingResponse:
    return GreetingResponse(message=f"Hello, {body.name}.")
```

FastAPI derives both models from the annotations here. Declare `request` and `response` when you want to compare the implementation with an independent design. For protected routes, place the rules in `checks` as in the [admin report example](../examples/niltest_authorization.py), then verify allowed and denied requests with [NilTest](authorization-testing.md). Pass a tuple of endpoint classes to `register()` to register routes from several files together.

The trial app's report declares authentication, an administrator role, and a reporting permission together.

```python
class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = (
        require_role(Role.ADMIN, current_role=current_role),
        require_permission(Permission.REPORT_READ, current_permissions=current_permissions),
    )

    @staticmethod
    def handler() -> StatusResponse:
        return StatusResponse(status="ok")
```

In 0.5, use a static `handler` for a short operation and `@AdminReport.bind` for a longer function. Both preserve normal Python signatures. A static base class with `method=GET, path=...` supports IDE navigation and checking with mypy and Pyright. The dynamic `GET("/...")` shorthand remains available at runtime.

Resolve the authenticated caller's role and permissions on the server. Use NilTest to cover unauthenticated requests, a role mismatch, a missing permission, and a permitted request.

## Audit on startup or in pytest

```python
from fasty_safety import Config, Ignore, Language, Mode, Security, protect


class SafetyConfig(Config):
    mode = Mode.STRICT
    language = Language.EN
    strict_ignores = True
    ignore = Ignore(Security.DOCS, reason="Internal documentation", location="/docs")


protect(app, config=SafetyConfig)
```

With `strict_ignores = True`, every exception needs a nonblank reason and location. Copy the exact `location` from a finding. Invalid exceptions raise `ValueError`. The default also accepts rule-wide exceptions. [Configuration scope](architecture.md)

`WARN` reports findings during startup. `STRICT` stops startup when findings remain. `OFF` disables automatic audit. A direct `audit()` still evaluates the configured rules. Use `Ignore(..., location="GET /legacy")` to scope an exception to one finding location.

```sh
python -m pytest --fasty-safety-app main:app --fasty-safety-lang en
```

Diagnostic language follows the OS by default. Set `Config.language`, `--lang`, or `--fasty-safety-lang` to choose `ja` or `en`. Rule IDs and JSON keys stay stable.

Audits use route metadata. Matching depends on supported route types and patterns. Use the [authorization test guide](authorization-testing.md) to verify what requests actually do.
