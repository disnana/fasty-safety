# What you can do with fasty-safety

[Home](index.md) · [日本語](../overview.md)

To inspect your app, install the package and run `fasty-safety inspect main:app` from the project directory. To try the full flow from a route declaration to a CI check, follow the walkthrough. [Installation](usage.md) · [Walkthrough](walkthrough.md)

## Understand an existing app

| Question | Where to start |
| --- | --- |
| Which routes, dependencies and models are registered? | [Inspect an app](usage.md) |
| Which routes lack a design or differ from it? | [Run an audit](usage.md) · [Look up a finding](features.md) |
| What changed since the last review? | [Export JSON and compare a baseline](baseline.md) |

## Write a route

| Goal | Guide or example |
| --- | --- |
| Declare a URL and share authentication across endpoints | [Development recipes](recipes.md) |
| Keep typed handlers separate from access rules | [Examples using `.bind`](examples.md) |
| Restrict an action by role, permission or ownership | [Authorization guards](guards.md) |
| Check the design at startup | [Startup audit](usage.md) · [How it works](architecture.md) |

## Verify behavior in CI

| Goal | Guide or example |
| --- | --- |
| Check who receives 401, 403 and 200 | [NilTest with pytest](authorization-testing.md) |
| Require protected state to stay unchanged on denial | [Revision test](authorization-testing.md#denial-state) |
| Check account isolation and concurrent refresh | [Trial application](validation.md) |
| Give an AI assistant focused JSON and identify missing tests | [Select routes](recipes.md#ai-review) · [Read state evidence](recipes.md#state-review) |

A structural audit compares declarations with registered routes. A request test verifies the cases and state that your test actually observes.
