# Contributing

Thanks for helping build Signal in the Noise. This page covers setup, where code goes, and what "done" means. The architecture is described in [docs/architecture.md](docs/architecture.md); the product and screen specs are in [design/dost/](design/dost/README.md) (read-only).

## Setup

You need Node 22+ (see `.nvmrc`) and Python 3.12.

```bash
npm run setup
```

This installs the root and web Node packages, creates `apps/api/.venv` with the API's dev requirements, and copies both `.env.example` files to `.env`. Then:

```bash
npm run dev
```

The web app runs on http://localhost:5173 and the API on http://localhost:8000 (interactive docs at `/docs`).

## Commands

All commands run from the repository root.

| Command | What it does |
| --- | --- |
| `npm run dev` | API (uvicorn, reload) and web (Vite) together |
| `npm test` | pytest with coverage, then Vitest with coverage |
| `npm run lint` | ruff, ruff format check, mypy strict; ESLint, Prettier check, `tsc` |
| `npm run format` | Prettier and ruff format, with ruff's safe fixes |
| `npm run build` | Production build of the web app |
| `npm run check` | Everything CI runs: lint, tests, build |

## Where code goes

**API** (`apps/api/app/`). Each layer imports only from the layers below it.

| You are adding | Put it in | Test it in |
| --- | --- | --- |
| An endpoint | `api/<area>.py` exposing `router`; it is discovered automatically, no registration | `tests/api/test_<area>.py` (HTTP status and body shape) |
| The logic behind it (caching, orchestration, fallbacks) | `services/<area>.py` | `tests/services/test_<area>.py` (call the function, no HTTP) |
| A response or request type | `domain/models.py`, mirrored in `apps/web/src/types.ts` | `tests/domain/test_models.py` |
| An outside data source | `data/<source>.py`, returning typed dicts and raising on failure | `tests/data/`, with the network mocked |
| Tables or queries | `store/` | `tests/store/` |
| Agents, citations, guardrails, portfolio, explain logic | the package of that name | the matching `tests/<package>/` folder |
| A new domain area (forecast, feed, shock) | a new package `app/<area>/` whose `__init__.py` docstring states what it owns | `tests/<area>/` |
| A one-off script (demo reset) | `apps/api/scripts/` | `tests/scripts/` |
| A setting | `core/config.py` (`Settings`) and `apps/api/.env.example` | `tests/core/test_config.py` |

Routers stay thin. Errors the client can act on are raised as `ApiError(status, code, detail)` with a `code` from the contract.

**Web** (`apps/web/src/`). Import across folders with the `@/` alias (`@/lib/api`); import within a folder with `./`.

| You are adding | Put it in |
| --- | --- |
| A screen, with its own hooks and components | `features/<area>/` (`<Page>.tsx`, `components/`, hooks), then point its route in `app/routes.tsx` at it |
| A hook used by several features (`useApi`, `useSSE`) | `hooks/` |
| A component used by several screens | `components/ui/` |
| A shell change (sidebar, top bar, footer) | `components/shell/` |
| A formatter or helper with no React | `lib/` |
| UI text | `i18n/en.ts` and `i18n/hi.ts` (a test fails if a Hindi key is missing) |
| A contract type | `types.ts`, mirrored in `apps/api/app/domain/models.py` |

Tests sit next to the code as `*.test.ts(x)`. Shared fixtures and the `mockFetch` helper are in `test/fixtures.ts`.

## Definition of done

- Behaviour is covered by tests that would fail if it broke: the main path, the edge cases and the error paths. Tests never touch the network (yfinance is blocked in `apps/api/tests/conftest.py`; `fetch` is stubbed in web tests).
- Coverage stays above the gates: API 95% (branch), web 95% statements and lines, 90% branches.
- `npm run check` passes. Fix lint and type findings at the root; don't silence them.
- New UI text exists in English and Hindi, uses plain words, and never reads as investment advice.
- The screen or endpoint was run for real, not only tested.

## Commits and pull requests

- Keep commits small and focused, with a subject that says what changed (`api: add /api/runs/latest`).
- Fill in the pull request template; link the issue it closes.
- `main` deploys to Render on push, so merge only when CI is green.

## Code style

- Python: ruff (lint and format, line length 120), mypy `--strict`. Type every function. Docstrings say what a function is for, in one or two plain sentences.
- TypeScript: typescript-eslint strict and stylistic (type-checked), jsx-a11y, react-hooks, Prettier (line width 120).
- Name constants instead of leaving magic numbers in code, and keep comments for the why, not the what.
