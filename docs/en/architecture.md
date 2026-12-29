# How it works

[Contents](index.md) · [日本語](../architecture.md)

fasty-safety reuses a Python design for FastAPI route registration, structural auditing, and authorization tests. It can also inspect an existing FastAPI app as it is.

1. **Declare the design.** An `Endpoint` class describes the method, path, authentication, dependencies, and models. Shared access requirements can be inherited from a base class.
2. **Register with FastAPI.** `register()` validates the declarations before adding routes and records the design on the app. FastAPI executes the dependencies.
3. **Check the registered structure.** The audit reads registered routes and dependencies and checks them against the recorded design or an explicitly supplied one.
4. **Verify requests.** The NilTest integration requires anonymous and allowed cases for protected routes and a denied case for routes with authorization checks. Endpoint declarations can also name application-specific cases that CI must see.

## What each check establishes

A structural audit verifies registered configuration and dependencies. Request tests verify denial, session revocation, and effects such as data staying unchanged after a denied request. Test results cover the executed cases and their expectations. Verify external reachability in the deployment environment.

Markdown and JSON design exports can include declarations and structural audit findings. See [authorization tests](authorization-testing.md) for request-level results.

[Features](features.md) · [Usage](usage.md)

## From registration to a request

Subclasses add to inherited `dependencies`, `checks` and `authorization_cases`. Declare the method and path on each route class and bind its handler there. A call to `register()` stages routes on a temporary router and adds them to the application after the whole batch validates.

The audit looks up declarations by HTTP method and path. It checks callable identity, `use_cache`, explicitly declared `scope`, and inclusion of required OAuth scopes in the dependency graph. When using a factory with existing routes, create the guard once and share that function between the route and design.

FastAPI resolves the dependencies on each request. Authentication establishes the caller, then guards evaluate their inputs. Raise an exception to deny access. Returning `False` from a custom dependency lets processing continue. Standard guards use their declared values directly. FastAPI resolves arguments for custom `Authorization` dependencies, so declarations like `roles` are not passed automatically.

## Resolving shared paths

`Endpoint.prefix` follows Python class inheritance. A subclass can replace it. Use an empty string or a path such as `/admin` without a trailing slash. A parameter such as `/teams/{team_id}` must be bound by the handler or a dependency. The class retains its declared `path`. Registration, audits, exports and required case names use `prefix + path`.

Each registration or audit builds its own literal path index and dynamic patterns. The number of pairwise comparisons still grows with dynamic routes. FastAPI handles request routing. [Shared policy example](recipes.md)

## Configuration scope

| Setting | Applies to | Decision |
| --- | --- | --- |
| `mode = Mode.STRICT` | Lifespan wrapped by `protect()` | Raises `AuditError` on remaining findings when lifespan runs |
| `strict_ignores = True` | Every structural audit | Requires a reason and location, and filters by rule ID and location |
| `require_unchanged_on_denial = True` | CLI / pytest | [Require state comparisons after denial](authorization-testing.md#denial-state) |
| `require_behavior_tests = True` | CLI audit and pytest audit item | Omitting the runner fails the overall result with `behavior=not_run` |

The reason documents an exception for reviewers. All findings sharing the rule and location are filtered together. Audit again after adding routes at runtime.

NilTest integration requires each required name exactly once and a successful overall run. Each case defines which HTTP methods, paths, responses and state changes it verifies. [Guard usage](guards.md) · [Examples](examples.md)

## Optional audit rules

Both default to off. [Configuration example](recipes.md)

- `SEC015` reports a missing or blank effective `purpose` on matched public declarations. Inherited purposes count. Reviewers evaluate the justification.
- `DES003` checks for a registered FastAPI `response_model`, including inferred return models. It skips HEAD, 1xx, 204, 205 and 304. Use a scoped `Ignore` for file or stream responses. Check actual response fields in request tests.
