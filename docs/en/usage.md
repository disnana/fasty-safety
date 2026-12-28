# Usage

[日本語](../usage.md)

## Install from the repository

The package requires Python 3.11 or newer and FastAPI 0.136.1 through the 0.136 patch series.

```sh
python -m pip install -e ".[test]"
python -m pytest
python -m mypy
```

## Inspect, audit, or export an existing app

```sh
fasty-safety inspect main:app
fasty-safety audit main:app
fasty-safety audit main:app --lang en --json
fasty-safety export main:app --output design.py
fasty-safety audit main:app --design design
```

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

### Require a role

```python
from fasty_safety import GET, Auth, Endpoint, require_role
from security import Role, authenticate, current_role


class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role(Role.ADMIN, current_role=current_role)
```

`current_role` is a FastAPI dependency that reads a server-controlled role for the authenticated user. The authentication dependency handles unauthenticated requests. The role check returns `403` when the role does not match. Return a member of the same enum when using an enum, or use strings on both sides. Markdown and JSON design exports show the required role and its source. See the [runnable example](../examples/niltest_authorization.py).

### Require a permission

Use `require_permission()` in `checks` to require an exact grant. A tuple of checks requires all of them to pass.

```python
from fasty_safety import GET, require_permission, require_role


class AdminReport(SessionEndpoint, method=GET, path="/admin/report"):
    checks = (
        require_role(Role.ADMIN, current_role=current_role),
        require_permission(Permission.REPORT_READ, current_permissions=current_permissions),
    )
```

`SessionEndpoint` declares the application's authentication dependency. The `current_permissions` dependency loads grants from server-side data for the authenticated user and returns a sequence or set. The guard requires an exact string or the same enum member, and returns `403` when the grant is missing. Markdown and JSON exports show the required permission and its source. [Runnable example](../examples/niltest_authorization.py)

### Check ownership

```python
from fasty_safety import PUT, require_owner
from security import AuthenticatedEndpoint, current_user_id, post_owner_id


class UpdatePost(AuthenticatedEndpoint, method=PUT, path="/posts/{post_id}"):
    checks = require_owner(actor_id=current_user_id, owner_id=post_owner_id)
```

`current_user_id` returns the identity from verified credentials. **`post_owner_id` must load the post on the server and return its stored owner ID.** The request's `author_id` is caller-supplied and cannot establish ownership. Use matching integer IDs or matching non-blank string IDs. Missing or mismatched IDs produce `403`. To preserve an existing error response, supply an `on_denied` function that returns an `HTTPException`.

`require_owner()` checks that the IDs match at request time. Put the owner ID in the application's update or delete condition to handle ownership changes between the check and the write. The trial app's `/refresh` update checks the session ID, account ID, and previous credential in the database query. See the [trial application](validation.md).

The class keyword form above makes the method and path visible to type checkers. Python class attributes and `class Health(GET("/health"))` also work. The latter uses a dynamic base class. See the [typed example](../examples/typed_service.py) for a complete application.

## Audit on startup or in pytest

```python
from fasty_safety import Config, Ignore, Language, Mode, Security, protect


class SafetyConfig(Config):
    mode = Mode.STRICT
    language = Language.EN
    ignore = Ignore(Security.DOCS, reason="Documentation is intentionally exposed")


protect(app, config=SafetyConfig)
```

`WARN` reports findings during startup. `STRICT` stops startup when findings remain. `OFF` disables automatic audit. A direct `audit()` still evaluates the configured rules. Use `Ignore(..., location="GET /legacy")` to scope an exception to one finding location.

```sh
python -m pytest --fasty-safety-app main:app --fasty-safety-lang en
```

Diagnostic language follows the OS by default. Set `Config.language`, `--lang`, or `--fasty-safety-lang` to choose `ja` or `en`. Rule IDs and JSON keys stay stable.

Audits use route metadata. Matching depends on supported route types and patterns. Use the [authorization test guide](authorization-testing.md) to verify what requests actually do.
