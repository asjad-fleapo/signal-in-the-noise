# Testing and quality

Every piece of logic lands with tests, and CI ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) runs all of the checks below on every push to `main` and every pull request.

```bash
npm run check
```

That runs lint and type checks for both apps, both test suites with coverage, and the web build. `npm test` and `npm run lint` run the parts on their own.

## Gates

| App | Tools | Coverage gate | Coverage now |
| --- | --- | --- | --- |
| API | pytest, pytest-cov (branch), ruff (incl. bandit security rules), ruff format, mypy `--strict` | 95% (`apps/api/pyproject.toml`) | 100% lines and branches |
| Web | Vitest, React Testing Library, @vitest/coverage-v8, ESLint (typescript-eslint strict type-checked, jsx-a11y, react-hooks), Prettier, `tsc` strict | 95% statements, functions and lines; 90% branches (`apps/web/vite.config.ts`) | 99% statements, 96% branches, 100% functions and lines |

CI also boots the API with the exact start command from `render.yaml` and waits for `/health`, so a broken entrypoint fails the build before it reaches Render. Coverage reports are uploaded as build artifacts.

## How the tests are organised

**API**: `apps/api/tests/` mirrors `apps/api/app/`, one folder per layer:

| Folder | Tests | Style |
| --- | --- | --- |
| `tests/api/` | Routes: status codes, body shape, error shape, headers; router discovery | `TestClient`, service mocked at the router's import |
| `tests/services/` | Market strip: fresh fetch, cache hit, open and closed TTLs, stale fallback from memory and from SQLite, failures retried and never overwriting the last good snapshot, 502 when nothing is saved | Call the service directly; data source and clock mocked |
| `tests/data/` | yfinance parsing (NaN rows, single bar, empty history, symbol fallback); NSE calendar (market hours, holidays, last close across weekends and holidays) | Fake `yf.Ticker` |
| `tests/store/` | Schema, append-only triggers, revision needs a reason, probability ranges, foreign keys, WAL, rollback, kv | Real SQLite in a temp file |
| `tests/domain/` | Contract validation: ranges, enums, aliases (`from`) | Pure pydantic |
| `tests/core/` | Settings from env (defaults, parsing, caching), `ApiError` handler | Plain dicts as the environment |
| `tests/explain/` | Mood rule at its thresholds, both languages present | Pure function |
| `tests/test_main.py` | App wiring: lifespan creates the DB, disclaimer on every response, CORS allow/deny and preflight, non-contract errors don't leak internals | `create_app()` per test |

Fixtures in `tests/conftest.py`: each test gets its own SQLite file through `DB_PATH`, settings are re-read, the market cache is reset, and any call to yfinance fails the test.

**Web**: tests sit next to the code as `*.test.ts(x)`:

| File | Tests |
| --- | --- |
| `lib/format.test.ts` | ₹ and Indian digit grouping, percentages with a real minus sign, chances, IST dates in EN and HI |
| `lib/api.test.ts` | `apiGet`: base URL, network failure → `network`, contract error body, non-JSON error |
| `lib/lastTicker.test.ts` | Default, upper-casing, empty value, blocked storage |
| `i18n/*.test.ts(x)` | Hindi has every English key; EN ⇄ HI switch persists; placeholders; blocked storage; labels in both languages |
| `features/market/useMarket.test.ts` | Loading, polling every 60 s, keeping the last good strip on failure, recovery, stopping on unmount |
| `components/shell/AppShell.test.tsx` | Nav links, footer, market strip states (loading, open, closed, stale, unavailable), active section per path, sidebar empty and filled states, language switch |
| `app/routes.test.tsx` | Every route renders in the shell, redirects to the default ticker, not-found, nav follows the opened ticker |

Web tests stub `fetch` with `mockFetch(routes)` from `src/test/fixtures.ts`; unknown paths get a contract-shaped 404.

## Adding tests

Test behaviour, not implementation: assert on what a user or client sees (rendered text, roles, JSON, status codes), cover the error paths, and never call the network. If a test needs a sleep, mock the clock instead.
