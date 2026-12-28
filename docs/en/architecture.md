# How it works

[日本語](../architecture.md)

fasty-safety reuses a Python design for FastAPI route registration, structural auditing, and authorization tests. It can also inspect an existing FastAPI app as it is.

1. **Declare the design.** An `Endpoint` class describes the method, path, authentication, dependencies, and models. Shared access requirements can be inherited from a base class.
2. **Register with FastAPI.** `register()` validates the declarations before adding routes and records the design on the app. FastAPI executes the dependencies.
3. **Check the registered structure.** The audit reads registered routes and dependencies and checks them against the recorded design or an explicitly supplied one.
4. **Verify requests.** The NilTest integration requires anonymous and allowed cases for protected routes and a denied case for routes with authorization checks. Endpoint declarations can also name application-specific cases that CI must see.

## What each check establishes

A structural audit verifies registered configuration and dependencies. Request tests verify denial, session revocation, and effects such as data staying unchanged after a denied request. Test results cover the executed cases and their expectations. Verify external reachability in the deployment environment.

Markdown and JSON design exports can include declarations and structural audit findings. See [authorization tests](authorization-testing.md) for request-level results.

[Features](features.md) · [Usage](usage.md)
