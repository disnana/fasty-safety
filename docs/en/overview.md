# What you can do

[Contents](index.md) · [日本語](../overview.md)

Use fasty-safety when taking over a FastAPI app, reviewing access rules, adding routes, or keeping authorization cases in CI.

| Situation | What you can verify or do |
| --- | --- |
| Take over an existing app | See which paths are registered and which dependencies and models they use. |
| Review authentication requirements | Mark routes as public or protected and check that their declared dependencies are registered. |
| Add a route | Declare its method, path, and authentication once and share that declaration between registration and auditing. |
| Share the design | Read it as a Markdown review document or compare routes and required cases using JSON. |
| Catch authorization regressions | Send real requests to verify that cross-account access is denied and that logout revokes a session. |

The [trial application](validation.md) shows these checks in a session-based service. See [how it works](architecture.md) for what each check establishes and [features](features.md) for the available APIs.
