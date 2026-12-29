# Trial application

[Contents](index.md) · [日本語](../validation.md)

The library is exercised against a local FastAPI service with session authentication. The trial covers route declaration, startup auditing, and authorization through real requests. The local service and its SQLite files are outside the public examples.

## Where fasty-safety fits

| Stage | What it does |
| --- | --- |
| Route design | Declares access requirements for all eight routes and requires both the administrator role and `report:read` on the admin report. |
| Startup | Registers routes from the design and audits the resulting configuration. |
| pytest and NilTest | Exercises the real app with temporary SQLite and checks access decisions and session state. |

## Behavior covered

The trial app disables Swagger UI, ReDoc and OpenAPI and allows the hosts `localhost`, `127.0.0.1` and `testserver`. It uses `Mode.STRICT` at startup and adds `require_behavior_tests = True` for tests. The audit checks public purposes and response models. Seven JSON routes have response models. Only the HTML file response at `GET /` is exempt from `DES003`.

- Anonymous requests cannot read the current user, log out, or refresh a session.
- Logout revokes both access and refresh for the session.
- Refresh attempts for another account or session are denied. After each denial, both accounts' session rows are unchanged in the in-memory database and on-disk SQLite, and the owner can still refresh.
- After refresh, both previous credentials are denied, and the new access credential works.
- When requests concurrently refresh the same credential, exactly one succeeds.
- The admin report returns `401` to an anonymous caller, `403` to a member with the grant or an administrator without it, and `200` to an administrator with `report:read`. NilTest verifies the actual HTTP method and path as well.

### Required refresh cases

| NilTest case | Expected behavior |
| --- | --- |
| `POST /refresh [anonymous]` | A request without valid credentials returns `401`. |
| `POST /refresh [forbidden]` | Requests for another account and another session each return `401`. After each refusal, both session rows stay unchanged in memory and on-disk SQLite. The owner can still refresh. |
| `POST /refresh [allowed]` | The owner can refresh and the response identifies the correct user. |
| `Refresh invalidates previous session credentials` | Refresh invalidates the old credentials and the new access credential works. |
| `Refresh rejects a missing owner ID without changing the session` | Missing input returns 422. |
| `Ownership guard rejects an unresolved owner without changing the session` | Unresolved owner ID returns 401. |
| `Ownership guard rejects an unresolved actor without changing the session` | Unresolved actor ID returns 401. |
| `Concurrent refresh accepts the previous credential only once` | Two simultaneous requests using the same old credential produce one `200` and one `401`. |

Local pytest runs against an in-process client by default. The regression suite can run without the live server or its database. Set `E2E_BASE_URL` explicitly to run the integration cases against a dedicated test server.

To try the same integration pattern, use the [runnable NilTest example](../examples/niltest_authorization.py) and the [authorization test guide](authorization-testing.md).

With `require_unchanged_on_denial = True`, 19 cases produced 15 verified comparisons of session rows or report grants. Omitting the `missing_actor` comparison left all 19 cases passing but failed the audit with `missing_comparison`.
