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
