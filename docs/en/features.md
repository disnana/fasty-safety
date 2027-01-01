# Features

[Contents](index.md) · [日本語](../features.md)

| Feature | Main API or command | What it provides |
| --- | --- | --- |
| Inspection | `inspect()` / `inspect` | Methods, paths, route order, dependencies, models, and exposed app settings |
| Design audit | `audit()` / `audit` | Finding IDs, locations, evidence, and suggested actions |
| Route review | `audit --summary` / `--context` | Review order, declaration origins, relative source locations, and unverified conditions |
| Evidence checks in CI | `require_guard_evidence` / `require_concurrent_update_evidence` | Observed standard guard denials and concurrent update outcomes |
| Route registration | `Endpoint.bind()` / `register()` | Registers declared methods, paths, and dependencies. Rejects missing authentication dependencies and detected route conflicts |
| Startup audit | `protect()` | Emits warnings, fails startup on findings, or disables automatic auditing |
| Request authorization | `require_role()` / `require_permission()` / `require_owner()` | Requires a role, an explicit permission, or matching owner IDs through `checks` |
| Design export | `export_design()` / `export` | Python drafts, Markdown review documents, and structured JSON |
| Authorization testing | NilTest integration and pytest plugin | Checks that required cases ran and passed. CI can require a behavior test run |

Audit messages and design exports support Japanese and English. Finding IDs and JSON keys stay stable.

[Guard usage](guards.md) · [Examples](examples.md) · [Configuration and behavior](architecture.md)

## Audit rules

| Rules | What they check |
| --- | --- |
| SEC001–SEC003 | Swagger UI, ReDoc, and OpenAPI settings |
| SEC004–SEC006 | Debug mode, broad CORS configuration, and the app-level host allowlist |
| SEC008–SEC010 | Undeclared authentication intent, missing dependencies, and routes without a matching design |
| SEC013–SEC014 | Conflicting requirements, overridden dependencies, and access declarations without a matching guard |
| SEC015 | Missing public purpose when `require_public_purpose` is enabled |
| DES003 | Missing FastAPI response model when `require_response_model` is enabled |
| DES001–DES002 | Missing routes and differences in models, status codes, deprecation, or path parameters |
| INS001–INS002 | Routes outside the HTTP audit and earlier routes that can handle the same request |

[How it works](architecture.md) · [Usage](usage.md) · [Authorization tests](authorization-testing.md)

[Share paths and authentication](recipes.md) · [Check design changes](baseline.md)
