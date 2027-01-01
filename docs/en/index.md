# fasty-safety

[日本語](../index.md)

**A Python library for checking whether FastAPI routes enforce the intended authentication and authorization.** Inspect an existing app, check it against a design, and use real requests to verify which callers are allowed or denied.

[End-to-end walkthrough](walkthrough.md) · [Development recipes](recipes.md) · [Run the examples](examples.md) · [Review changes in CI](baseline.md)

[What you can do](overview.md)

## Find a task

| Goal | Instructions and code | What to check |
| --- | --- | --- |
| Review an existing API | [Inspect, audit and export](usage.md) | [Rules and finding IDs](features.md) |
| Develop with type hints | [Runnable examples](examples.md) | [Registration and inheritance](architecture.md) |
| Restrict an operation | [Authorization guards](guards.md) | [Report access decisions](examples.md) |
| Verify access in CI | [NilTest and pytest](authorization-testing.md) | [Session checks](validation.md) |
| Review authorization with an AI tool | [Export JSON for one route](recipes.md#ai-review) | [Design changes and test results](baseline.md) |

## Documentation

- [What you can do](overview.md) — when to adopt fasty-safety and what you can verify
- [How it works](architecture.md) — how design, route registration, audits, and authorization tests fit together
- [Features](features.md) — APIs, outputs, and audit rules
- [Usage](usage.md) — installation, CLI, Python API, and startup auditing
- [Authorization tests](authorization-testing.md) — required NilTest cases and pytest integration
- [Trial application](validation.md) — logout, cross-account access, token rotation, and concurrent refresh

## Frequently asked questions

### What does fasty-safety do?

Declare FastAPI access policies in Python and check them against registered routes. The library also provides authorization guards for roles, permissions, and ownership, plus tools to test allowed and denied requests.

### Does fasty-safety provide an authentication provider?

No. Your app supplies its authentication method and identity data. fasty-safety helps audit the routes and access rules your app declares, and test its authorization checks.

### Can I verify authorization rules in CI?

Yes. NilTest and pytest integrations run required allowed and denied cases. A design JSON baseline also lets CI detect changes to routes and access policies. See [authorization tests](authorization-testing.md) and [design baselines](baseline.md).

### How do I get started?

With Python 3.11 or later, run `python -m pip install fasty-safety`, then run `fasty-safety inspect main:app` from your app directory. See the [usage guide](usage.md).
