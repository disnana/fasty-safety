# fasty-safety

[日本語](../index.md)

**A Python library for checking whether FastAPI routes enforce the intended authentication and authorization.** Inspect an existing app, check it against a design, and use real requests to verify which callers are allowed or denied.

- [What you can do](overview.md) — when to adopt fasty-safety and what you can verify
- [How it works](architecture.md) — how design, route registration, audits, and authorization tests fit together
- [Features](features.md) — APIs, outputs, and audit rules
- [Usage](usage.md) — installation, CLI, Python API, and startup auditing
- [Authorization tests](authorization-testing.md) — required NilTest cases and pytest integration
- [Trial application](validation.md) — logout, cross-account access, token rotation, and concurrent refresh
