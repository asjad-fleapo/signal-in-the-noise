# Architecture decision records

Short notes on choices that shape the code: the context, what we chose, and what follows from it. Add one when a choice would surprise a new contributor, numbered in order.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-monorepo-on-render.md) | One repo, two apps, one Render Blueprint | Accepted |
| [0002](0002-sqlite-append-only-ledger.md) | SQLite with an append-only forecast ledger | Accepted |
| [0003](0003-layered-api-package.md) | A layered `app` package for the API | Accepted |
| [0004](0004-provider-agnostic-llm.md) | LLM provider chosen by environment variable | Accepted |
| [0005](0005-eslint-at-the-root.md) | ESLint runs from the repo root | Accepted |
| [0006](0006-mesh-api-gateway.md) | Every model call goes through the Mesh API gateway | Accepted |
