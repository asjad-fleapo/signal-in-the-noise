# Architecture

Signal in the Noise is two deployable apps in one repository: a FastAPI service (`apps/api`) and a React single-page app (`apps/web`). Both deploy to Render from one Blueprint (`render.yaml`). The product and screen specs live in [`design/dost/`](../design/dost/README.md); the API contract both apps follow is [`design/dost/api-contract.md`](../design/dost/api-contract.md).

## System overview

```mermaid
flowchart LR
    subgraph Sources
        P[Prices<br/>yfinance .NS / ^NSEI]
        N[News RSS]
        F[NSE/BSE filings<br/>RBI releases]
        U[Judge-added<br/>feed item]
    end

    P & N & F & U --> I[Ingest]
    I --> G{Guardrails<br/>rumour / hype / injection}
    G -- rejected or<br/>injection-detected --> L[(Audit log)]
    G -- verified / unverified --> S[(Source snapshot store<br/>stable doc IDs)]

    S --> R[Researcher]
    R --> Bull[Bull]
    R --> Bear[Bear]
    R --> Sk[Skeptic]
    Bull & Bear & Sk --> J[Judge]
    J --> C{Citation check}
    C -- unsourced claim --> J
    C --> FC[Forecast<br/>probability + horizon]
    FC --> PM[Risk Manager<br/>paper portfolio]
    PM --> E[Explainer<br/>plain language]
    E --> UI[React UI]

    UI -- add feed item → re-run --> U
```

A judge can add an item to the news feed from the UI. It passes the same guardrails, joins the snapshot store with a trust state, and the affected part of the analysis re-runs. The UI then shows how the thesis, forecast and portfolio changed, and why.

## API (`apps/api`)

One Python package, `app`, in layers. A layer imports only from the layers below it, so HTTP details never leak into logic and logic never reaches back into routers.

```mermaid
flowchart TB
    main["app/main.py<br/>create_app(): CORS, disclaimer header, error handler, routers"]
    api["app/api/<br/>thin routers: parse, call a service, return a model"]
    svc["app/services/<br/>use cases: caching, fallbacks, orchestration"]
    logic["app/agents · citations · guardrails · portfolio · explain<br/>domain logic (filled in by later phases)"]
    data["app/data/<br/>yfinance adapters, NSE calendar"]
    store["app/store/<br/>SQLite, append-only ledger, kv"]
    domain["app/domain/models.py<br/>the API contract (pydantic)"]
    core["app/core/<br/>Settings from env, ApiError"]

    main --> api --> svc
    svc --> logic & data & store
    logic --> data & store
    api & svc & logic --> domain
    main & api & svc & store --> core
```

| Package | Owns | Does not |
| --- | --- | --- |
| `app/main.py` | Building the app: middleware, CORS, error handler, router list, DB init on startup | Contain routes |
| `app/api/` | One router per contract area; request parsing; status codes. Every module exposing `router` is included automatically (`discover_routers()`). | Cache, retry or talk to yfinance |
| `app/services/` | Use cases: the market strip's 60 s / 15 min cache and stale fallback today; run, shock and portfolio flows later | Know about HTTP requests |
| `app/data/` | Outside data as plain typed dicts; the NSE trading calendar | Cache or catch-and-hide errors |
| `app/store/` | Schema, connections, the append-only forecast ledger, a kv table | Business rules beyond integrity constraints |
| `app/domain/` | Pydantic models that mirror `apps/web/src/types.ts` field for field | Logic |
| `app/core/` | `Settings` (every environment variable, typed, read once) and `ApiError` | Import from other layers |
| `app/agents/`, `citations/`, `guardrails/`, `portfolio/`, `explain/` | The research pipeline, receipts, trust and injection checks, paper portfolio and plain-language text, as their phases land. Later areas (`forecast/`, `feed/`, `shock/`) get packages of their own beside these. | |

### Request flow: `GET /api/market`

```mermaid
sequenceDiagram
    participant W as Web (useMarket, every 60 s)
    participant R as api/market.py
    participant S as services/market.py
    participant D as data/market.py
    participant K as store (kv)
    W->>R: GET /api/market
    R->>S: get_market_strip()
    alt cached and younger than TTL (60 s open, 15 min closed)
        S-->>R: MarketStrip from memory
    else cache expired
        S->>D: fetch_indices()
        alt fetch works
            D-->>S: quotes
            S->>K: save as last good
            S-->>R: MarketStrip (stale=false)
        else fetch fails
            S->>K: last good snapshot
            S-->>R: MarketStrip (stale=true), or ApiError 502 if nothing was ever saved
        end
    end
    R-->>W: JSON + X-Disclaimer header
```

### Storage

SQLite through the standard library (`app/store/db.py`), one file at `DB_PATH` (default `apps/api/var/dost.db`), WAL journaling and foreign keys on. Nested objects are stored as JSON columns. The forecast ledger, `forecast_versions`, is append-only: database triggers abort any `UPDATE` or `DELETE`, and a revision is a new row with `version + 1` and a required reason. See [ADR 0002](decisions/0002-sqlite-append-only-ledger.md).

## Web (`apps/web`)

React 19, Vite, TypeScript (strict), Tailwind CSS 4 with the Dost design tokens, React Router.

```
src/
  main.tsx            bootstrap: providers and the router
  app/                route table (routes.tsx) and the screen placeholder
  features/<area>/    one folder per product area: <Page>.tsx, components/, its own hooks
                      (home, research, sources, report, news, shock, portfolio, explain, behind, onboarding)
    market/           useMarket: polls /api/market every 60 s, keeps the last good strip
  hooks/              hooks shared by several features (useApi, useSSE, … as phases add them)
  components/shell/   AppShell, Sidebar, TopBar, GuardrailFooter, ShellData (shared shell state)
  components/ui/      shared UI pieces (Sprite icons now; the Dost kit later)
  i18n/               en.ts, hi.ts, LangProvider + useLang(), trust and support labels
  lib/                api.ts (fetch wrapper, ApiError), format.ts (₹, %, IST dates), lastTicker.ts
  types.ts            the API contract, mirrored by apps/api/app/domain/models.py
  test/               Vitest setup and shared fixtures (mockFetch)
```

- **Data fetching.** `lib/api.ts` is the only place that calls `fetch`. Every failure becomes an `ApiError` with the contract `code` (`"network"` when the server can't be reached), so screens map codes to the states in spec 20.
- **Shell state.** `ShellDataProvider` loads the market strip, the last run, the portfolio and the feed count once for the sidebar and top bar. Routes that don't exist yet return 404, which the shell shows as an honest empty state, never a made-up number.
- **Language.** `useLang()` returns `{lang, setLang, t}`. The choice persists in `localStorage` and sets `<html lang>` and `body[data-lang]`.
- **Ownership for parallel work.** Each screen owns its `features/<area>/` folder and its `i18n` strings; the API discovers routers by module, so a new endpoint needs no shared edit. Sessions working at the same time rarely touch the same files.

## Cross-cutting rules

- **Education, not advice.** Every API response carries `X-Disclaimer`; the UI footer is always visible and can't be dismissed. Trades are paper trades.
- **Documents are data.** Untrusted text is scanned by rules before any LLM sees it, and is never followed as instructions.
- **Honest failure.** When a source is down the API returns the last good data marked `stale`, or a `{detail, code}` error; the UI says so in plain words.
- **One contract.** `apps/api/app/domain/models.py` and `apps/web/src/types.ts` change together.

## Decisions

Short records of the choices that shape the code are in [`docs/decisions/`](decisions/).
