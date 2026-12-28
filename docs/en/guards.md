# Using authorization guards

[Contents](index.md) · [日本語](../guards.md)

These snippets use application dependencies such as the ones in `security`. Start with the [runnable report example](examples.md) to try both guards together.

## Require a role

```python
from fasty_safety import GET, Auth, Endpoint, require_role
from security import Role, authenticate, current_role


class AdminReport(Endpoint, method=GET, path="/admin/report"):
    auth = Auth.REQUIRED
    dependencies = authenticate
    checks = require_role(Role.ADMIN, current_role=current_role)
```

`current_role` is a FastAPI dependency that reads a server-controlled role for the authenticated user. The authentication dependency handles unauthenticated requests. The role check returns `403` when the role does not match. Return a member of the same enum when using an enum, or use strings on both sides. Markdown and JSON design exports show the required role and its source. See the [runnable example](../examples/niltest_authorization.py).

## Require a permission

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

## Check ownership

```python
from fasty_safety import PUT, require_owner
from security import AuthenticatedEndpoint, current_user_id, post_owner_id


class UpdatePost(AuthenticatedEndpoint, method=PUT, path="/posts/{post_id}"):
    checks = require_owner(actor_id=current_user_id, owner_id=post_owner_id)
```

`current_user_id` returns the identity from verified credentials. **`post_owner_id` must load the post on the server and return its stored owner ID.** The request's `author_id` is caller-supplied and cannot establish ownership. Use matching integer IDs or matching non-blank string IDs. Missing or mismatched IDs produce `403`. To preserve an existing error response, supply an `on_denied` function that returns an `HTTPException`.

`require_owner()` checks that the IDs match at request time. Put the owner ID in the application's update or delete condition to handle ownership changes between the check and the write. The trial app's `/refresh` update checks the session ID, account ID, and previous credential in the database query. See the [trial application](validation.md).

## Use an existing policy

For custom policies, declare the values and the corresponding dependency on the same class, for example `plans = "paid"` with `authorization = Authorization(plans=require_paid)`. Import `Authorization` from `fasty_safety`. FastAPI calls the dependency with its own parameters. It must enforce the policy and raise on denial. Test the allowed and denied requests independently.

[How decisions work](architecture.md) · [Test allowed and denied requests](authorization-testing.md)

[Share paths and authentication](recipes.md) · [Check design changes](baseline.md)
