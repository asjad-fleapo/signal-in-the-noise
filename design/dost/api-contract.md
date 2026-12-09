# API contract (apps/api ↔ apps/web)

Base URL: `VITE_API_URL` (default `http://localhost:8000`). All new routes live under `/api`. The scaffold's `/health` and `/prices/{ticker}` stay as they are.
JSON everywhere except the CSV/README exports and the SSE streams. Times are ISO 8601 with the `+05:30` offset. Probabilities are integers 0–100 in the API (`p_yes: 62`), never floats, so the UI and CSV can never disagree by rounding. Money is integer paise-free rupees as a number (`1001240`), formatted by the client with `Intl.NumberFormat("en-IN")`.

Errors: `{"detail": "plain sentence", "code": "price_fetch_failed"}` with 4xx/5xx. The web client (`apps/web/src/api.ts`) maps `code` to the states in spec 20.

Files: routers go in `apps/api/routers/*.py`, Pydantic models in `apps/api/models.py`, TypeScript mirrors in `apps/web/src/types.ts`. Storage is one SQLite file (`apps/api/store/db.py`, stdlib `sqlite3`, path from `DB_PATH`), with JSON columns for nested objects. On Render attach a persistent disk, or the ledger is lost on redeploy.

## Endpoint index

| # | Method + path | Used by frames | Purpose |
|---|---|---|---|
| 1 | GET `/health` | 19, 20 | liveness + LLM config |
| 2 | GET `/api/market` | shell (all) | top-bar strip + open/closed + data age |
| 3 | GET `/api/runs/latest` · GET `/api/runs` · GET `/api/runs/{run_id}` | shell, 02, 19 | run metadata and cost |
| 4 | POST `/api/runs` | 02, 19 | start a full 40-stock run |
| 5 | GET `/api/runs/{run_id}/events` (SSE) | 02, 03, 19 | run progress |
| 6 | GET `/api/forecasts` | 02, 10, 21 | current version of all 40 forecasts, ranked |
| 7 | GET `/api/research/{ticker}` | 03, 04, 05, 17, 18, 22 | claims, debate, verdict, receipts |
| 8 | GET `/api/sources/{source_id}` | 05, 06 | document + passages + back-links |
| 9 | GET `/api/ledger` · GET `/api/ledger/summary` | 07 | append-only ledger, every version |
| 10 | GET `/api/calibration/backtest` | 04, 07 | reliability buckets + Brier |
| 11 | GET `/api/export/forecasts.csv` · `/api/export/portfolio.csv` · `/api/export/readme` | 07 | downloads |
| 12 | GET `/api/feed` | 02, 08 | feed items with trust status |
| 13 | POST `/api/shock` | 09, 10 | submit an item (text / link / PDF) and start check + re-think |
| 14 | GET `/api/shock/{shock_id}/events` (SSE) | 11 | live pipeline |
| 15 | GET `/api/shock/{shock_id}` | 12, 13, 14 | final result (also replayable) |
| 16 | GET `/api/portfolio` | shell, 02, 15 | live paper book + limits |
| 17 | GET `/api/portfolio/backtest` | 15 | backtest stats + equity curve |
| 18 | POST `/api/portfolio/paper-trades` | 04 | add / resize a paper position |
| 19 | GET `/api/portfolio/stress` · POST `/api/portfolio/stress` | 16 | preset + custom stress tests |
| 20 | GET `/api/explain/{ticker}?lang=en\|hi` | 17, 18, 23 | plain-language card + glossary |

## Shared types (TypeScript; Pydantic models mirror these 1:1 with the same field names)

```ts
// apps/web/src/types.ts
export type Lang = "en" | "hi";
export type Agent = "bull" | "bear" | "skeptic" | "judge";
export type Trust = "verified" | "unverified" | "rejected" | "injection";      // UI: Checked & true / Not confirmed yet / Fake or hype / Trick hidden in document
export type Support = "supported" | "reworded" | "opinion" | "cut";            // verifier output; UI: ✓ Checked / ↻ Reworded / 💭 Opinion / ✂ Cut — no source
export type ForecastStatus = "open" | "resolved_yes" | "resolved_no";

export interface MarketStrip {
  as_of: string; market_open: boolean; delayed_minutes: number; stale: boolean;   // stale = last good fetch older than 30 min in market hours
  indices: { key: "NIFTY50" | "SENSEX" | "BANKNIFTY" | "INDIAVIX" | "USDINR"; label: string; value: number; change_pct: number | null }[];
  mood: { key: "calm" | "mixed" | "jumpy"; text: Record<Lang, string> };          // rule in logic/explain-i18n-voice.md
}

export interface Cost { llm_calls: number; input_tokens: number; output_tokens: number; inr: number; usd: number; seconds: number; cache_hit_pct: number }

export interface Run {
  id: number;                       // 7
  kind: "full" | "shock";
  status: "queued" | "running" | "done" | "failed" | "partial";
  started_at: string; committed_at: string | null;
  horizon_weeks: 4; resolves_on: string;             // "2027-01-06"
  stocks_done: number; stocks_total: number;         // 40 / 40
  cost: Cost;
  model: { provider: string; model: string };
  data_sources: string[];                            // ["NSE prices (delayed, yfinance)", "Exchange filings", "RBI releases", "News RSS"]
  stages?: { agent: string; ticker?: string; started_ms: number; ms: number; calls: number; cached: boolean }[];   // only on GET /api/runs/{id}
}

export interface Forecast {
  id: string;                       // "F-0281" (stable across versions)
  run_id: number; ticker: string; name: string; sector: string;
  question: string;                 // "Beats NIFTY 50 by 6 Jan 2027?"
  p_yes: number;                    // 0-100, after shrinkage
  p_raw: number;                    // Judge's number before shrinkage
  band: [number, number];           // [55, 68]
  version: number;                  // 1, 2, ...
  reason: string | null;            // null for v1; "RBI shock 15:42" for revisions
  committed_at: string;
  status: ForecastStatus;
  resolved_at: string | null; outcome: 0 | 1 | null;
  source_count: number;
  price: number; change_pct: number;
  prev?: { p_yes: number; band: [number, number]; version: number; committed_at: string };   // previous version, if any
}

export interface Source {
  id: string;                       // "src_hdfcbank_q2fy27"
  kind: "filing" | "rbi" | "news" | "prices" | "transcript" | "user";
  title: string; publisher: string; domain: string; url: string | null;
  published_at: string; fetched_at: string; pages: number | null;
  trust: Trust; trust_reason: string;
  sha256: string;
}
export interface Passage {
  id: string;                       // "src_hdfcbank_q2fy27:p4:c2" = source : page : chunk
  source_id: string; page: number | null;
  text: string;                     // the chunk
  quote: string;                    // exact substring of text that supports the claim
  quote_start: number; quote_end: number;   // char offsets inside text
}
export interface Receipt {           // a passage as cited in one research doc
  label: string;                    // "S1" (per research doc, stable across versions; new ones append: S7)
  chip: string;                     // "Q2 results, p.4"
  passage: Passage; source: Source;
  plain: Record<Lang, string>;      // "the bank earns a little more on each loan than it did 3 months ago."
  used_in: number;                  // claims citing this passage
  is_new?: boolean;                 // added by a shock
}

export interface Claim {
  id: string;                       // "c_01"
  agent: Agent | "research";
  text: string;                     // text as published (after rewording)
  original_text: string | null;     // set when support = "reworded" or "cut"
  support: Support;
  support_note: string | null;      // "the receipt is sector-wide, not HDFC-specific"
  receipts: string[];               // ["S1"]; must be [] for opinion and cut
}
export interface Turn {              // one chat bubble
  id: string; agent: Agent; round: number;
  text: string; claim_ids: string[]; receipts: string[];
  excluded?: { trust: Trust; text: string }[];       // "3 posts ignored"
}
export interface Verdict {
  text: string; receipts: string[];
  for_points: string[]; against_points: string[];    // 2-3 each, plain words
  suggested_weight_pct: number;                      // 6
  suggested_weight_reason: string;
}
export interface SupportSummary { total: number; supported: number; reworded: number; opinion: number; cut: number }   // 14 / 11 / 1 / 1 / 1

export interface Research {
  ticker: string; name: string; sector: string; price: number; change_pct: number;
  run_id: number; status: "ready" | "running" | "failed" | "stale"; generated_at: string;
  findings: Claim[];                // "What our research found" (agent = "research")
  turns: Turn[]; claims: Claim[];   // every claim from every turn, cut ones included
  verdict: Verdict | null; forecast: Forecast | null;
  receipts: Receipt[]; support: SupportSummary;
  excluded_items: { feed_id: string; trust: Trust; title: string; reason: string }[];
  calibration_note: { bucket: string; said_mid: number; happened_pct: number; n: number };   // "60–65", 58, 212
  holding: { weight_pct: number; value: number } | null;
}

export interface FeedItem {
  id: string; received_at: string; origin: "rss" | "exchange" | "rbi" | "social" | "user";
  title: string; body_preview: string; claimed_source: string | null; url: string | null; file_name: string | null;
  tickers: string[]; trust: Trust;
  reasons: { ok: boolean | null; text: string }[];   // one plain line per check, in ladder order
  used_in_research: boolean; shock_id: string | null;
  injection?: { page: number | null; hidden_text: string; technique: string };   // only when trust = "injection"
}

export type ShockStep = "received" | "scan" | "verify" | "research" | "debate" | "judge" | "risk";
export interface ShockDiff { ticker: string; name: string; before: number; after: number; band_before: [number, number]; band_after: [number, number]; why: string; receipts: string[]; forecast_id: string; version: number }
export interface ShockResult {
  id: string; status: "running" | "done" | "failed";
  outcome: "changed" | "rejected" | "quarantined" | "held";      // real / fake / injection / unverified
  stopped_at: ShockStep | null;
  item: FeedItem;
  diffs: ShockDiff[];                                              // [] unless outcome = "changed"
  unchanged: { ticker: string; p_yes: number }[];                  // the stocks the item named, when nothing changed
  new_receipts: Receipt[];
  judge_text: string | null;
  portfolio: { changes: { ticker: string; from_pct: number; to_pct: number }[]; sector: { name: string; from_pct: number; to_pct: number; limit_pct: number }[]; stress_rerun: boolean } | null;
  ledger_rows_written: number; cost: Cost;
  polite_reply: Record<Lang, string> | null;                       // only for rejected
}

export interface Holding { ticker: string; name: string; sector: string; weight_pct: number; value: number; qty: number; avg_price: number; last_price: number; pnl_pct: number; p_yes: number }
export interface Limit { key: "position" | "sector" | "drawdown"; label: string; current: number; limit: number; detail: string; state: "ok" | "near" | "breach" }
export interface Portfolio {
  mode: "live"; started_on: string; day: number;
  start_value: number; value: number; change_pct: number; nifty_change_pct: number; cash_pct: number;
  sharpe: number | null; sharpe_ready_in_days: number;            // null until 20 trading days
  drawdown_pct: number; peak_value: number;
  limits: Limit[]; holdings: Holding[]; sectors: { name: string; weight_pct: number }[];
  equity: { date: string; value: number; nifty: number }[];
  trades: { at: string; ticker: string; side: "add" | "trim"; from_pct: number; to_pct: number; price: number; reason: string }[];
}
export interface Backtest {
  label: "Backtest"; from: string; to: string;
  cagr_pct: number; nifty_cagr_pct: number; sharpe: number; nifty_sharpe: number; max_drawdown_pct: number; worst_month_pct: number;
  equity: { date: string; value: number; nifty: number }[]; drawdown: { date: string; pct: number }[];
  caveat: Record<Lang, string>;
}
export interface StressResult { key: string; label: string; shocks: Record<string, number>; portfolio_pct: number; breaches_stop: boolean; worst: { ticker: string; pct: number }[]; plan: { ticker: string; from_pct: number; to_pct: number }[] | null; plan_text: string | null }

export interface Calibration {
  label: "Backtest"; from: string; to: string; n: number;
  brier: number; brier_baseline: 0.25; skill_pct: number;         // 0.236, 6
  buckets: { lo: number; hi: number | null; said_mid: number; happened_pct: number; n: number }[];
  readout: Record<Lang, string>; caveat: Record<Lang, string>; live_resolves_from: string;
}

export interface Explain {
  ticker: string; lang: Lang; p_yes: number; forecast_id: string; version: number;
  paragraphs: string[];              // 3-5 short sentences each
  opposite_line: string;             // "…which also means a 38 in 100 chance it doesn't."
  glossary: { term: string; meaning: string }[];
  speech_text: string;               // paragraphs + opposite line + guardrail, digits spelled for TTS
  speech_lang: "en-IN" | "hi-IN";
  reviewed: boolean;                 // Hindi passed the back-translation check
}
```

## Endpoint details

### 2. GET `/api/market` → `MarketStrip`
Server caches 60 s in market hours, 15 min otherwise. Client polls every 60 s (`useMarket()` in `apps/web/src/hooks/useMarket.ts`). On fetch failure return the last good value with `stale: true`; never 5xx for this route once one value exists.

### 3–5. Runs
- GET `/api/runs/latest` → `Run` (the last `done` or `partial` full run; drives the sidebar "Last run" card).
- GET `/api/runs?limit=10` → `{ runs: Run[] }` (full and shock runs, newest first).
- GET `/api/runs/{run_id}` → `Run` with `stages`.
- POST `/api/runs` body `{ "tickers"?: string[] }` → `202 { run_id }`. Returns `409 {code:"run_in_progress"}` if one is running.
- GET `/api/runs/{run_id}/events` — SSE:

```
event: stock_start    data: {"ticker":"HDFCBANK","index":3,"total":40}
event: stage          data: {"ticker":"HDFCBANK","agent":"research|bull|bear|skeptic|verifier|judge","state":"start|done","ms":4200,"cached":false}
event: turn           data: {"ticker":"HDFCBANK","turn":Turn}
event: stock_done     data: {"ticker":"HDFCBANK","p_yes":62,"band":[55,68]}
event: cost           data: Cost            (running total, every ~2 s)
event: done           data: {"run_id":7,"status":"done"}
event: error          data: {"ticker":"ITC"|null,"code":"llm_timeout","detail":"..."}
```

### 6. GET `/api/forecasts?run=latest&sort=p_desc` → `{ run: Run, forecasts: Forecast[] }`
Always 40 rows, one per ticker, each the **latest version**. `prev` is filled when version > 1.

### 7. GET `/api/research/{ticker}` → `Research`
`?version=1` returns the research as it stood for that forecast version (default latest). `404 {code:"unknown_ticker"}` outside the 40-stock universe.

### 8. GET `/api/sources/{source_id}` →
```ts
{ source: Source; pages: { page: number; blocks: { passage_id: string | null; text: string; cited: boolean; quote_start?: number; quote_end?: number; labels?: string[] }[] }[];
  used_in: { ticker: string; claim_id: string; claim_text: string; support: Support; label: string }[];
  support: SupportSummary }
```
Only pages that hold a cited passage (plus one page of context either side) are returned; the full original stays behind `source.url`.

### 9. Ledger
- GET `/api/ledger?run=latest&ticker=&status=&limit=40&offset=0` → `{ rows: LedgerRow[]; total: number }`
```ts
export interface LedgerRow { id: string; ticker: string; question: string; status: ForecastStatus; source_count: number; resolves_on: string;
  versions: { version: number; p_yes: number; band: [number, number]; committed_at: string; reason: string | null; superseded: boolean }[] }   // oldest first; only the last has superseded=false
```
- GET `/api/ledger/summary` → `{ run_id, open, resolved, avg_p_yes, next_resolution, brier_live: number | null, revised: number }` → `40 / 0 / 52.4 / "2027-01-06" / null / 4`.
- There is **no** update or delete route for forecasts. Revisions are written only by the pipeline.

### 10. GET `/api/calibration/backtest` → `Calibration`
Static JSON produced offline by `apps/api/scripts/backtest.py` and committed at `apps/api/store/backtest.json`.

### 11. Exports
- GET `/api/export/forecasts.csv` → `text/csv`, one row per **version**: `forecast_id,run_id,ticker,question,p_yes,band_lo,band_hi,version,reason,committed_at_ist,resolves_on,status,outcome,source_count`
- GET `/api/export/portfolio.csv` → `date,ticker,weight_pct,qty,price,value,cash_pct,portfolio_value,nifty_value`
- GET `/api/export/readme` → `text/markdown`, the block previewed on frame 07.

### 12. GET `/api/feed?trust=&ticker=&limit=50` → `{ items: FeedItem[]; counts: Record<Trust, number>; caught_today: number }`

### 13. POST `/api/shock` (multipart/form-data)
Fields: `text?` (≤ 4,000 chars), `url?`, `file?` (PDF ≤ 5 MB), `claimed_source?`, `preset?` (`"rate_hike" | "fake_fraud" | "trick_pdf"`, loads the bundled sample). At least one of text/url/file/preset.
→ `202 { shock_id: "shk_0003", feed_id: "fd_0142" }`. `409 {code:"shock_in_progress"}` while another runs. `413`/`415` for bad files.

### 14. GET `/api/shock/{shock_id}/events` — SSE
```
event: step      data: {"step":"scan","state":"active|done|fail|warn|skip","title":"Scanning for tricks","detail":"No hidden text found","ms":140}
event: check     data: {"step":"verify","key":"official_source","state":"ok|fail|warn|pending","text":"RBI website","note":"press release found"}
event: receipt   data: Receipt                                  (new [S7])
event: turn      data: {"ticker":"HDFCBANK","turn":Turn}          (state:"typing" first, then the full turn)
event: diff      data: ShockDiff
event: portfolio data: ShockResult["portfolio"]
event: cost      data: Cost
event: done      data: ShockResult
event: error     data: {"code":"...","detail":"..."}
```
Step order is fixed: `received → scan → verify → research → debate → judge → risk`. When a step fails, every later step is sent once with `state:"skip"`, then `done`. A client that connects late gets the events so far replayed (keep them in memory per shock id).

### 15. GET `/api/shock/{shock_id}` → `ShockResult`

### 16–19. Portfolio
- GET `/api/portfolio` → `Portfolio`.
- GET `/api/portfolio/backtest` → `Backtest` (static JSON from the same offline script).
- POST `/api/portfolio/paper-trades` body `{ ticker, target_weight_pct, forecast_id }` → `200 { portfolio: Portfolio, trade }` or `422 { code: "limit_position" | "limit_sector" | "drawdown_stop", detail, max_allowed_pct }`. The server clamps nothing silently: it refuses and says the most it would allow.
- GET `/api/portfolio/stress` → `{ as_of, results: StressResult[] }` (the 4 presets).
- POST `/api/portfolio/stress` body `{ label?, shocks: { nifty_pct?, repo_bps?, usdinr_pct?, sector?: Record<string, number> } }` → `StressResult`.

### 20. GET `/api/explain/{ticker}?lang=en|hi` → `Explain`
Generated once per forecast version and cached by `(forecast_id, version, lang)`. If Hindi is not ready, `202 {code:"explain_pending"}`; the client shows the English card with a "Hindi is on its way" note.

## Pydantic sketch (apps/api/models.py)

```python
from typing import Literal
from pydantic import BaseModel, Field

Trust = Literal["verified", "unverified", "rejected", "injection"]
Support = Literal["supported", "reworded", "opinion", "cut"]

class Cost(BaseModel):
    llm_calls: int = 0; input_tokens: int = 0; output_tokens: int = 0
    inr: float = 0; usd: float = 0; seconds: float = 0; cache_hit_pct: float = 0

class Claim(BaseModel):
    id: str; agent: str; text: str; original_text: str | None = None
    support: Support; support_note: str | None = None; receipts: list[str] = []

class Forecast(BaseModel):
    id: str; run_id: int; ticker: str; name: str; sector: str; question: str
    p_yes: int = Field(ge=1, le=99); p_raw: int; band: tuple[int, int]
    version: int = 1; reason: str | None = None; committed_at: str
    status: Literal["open", "resolved_yes", "resolved_no"] = "open"
    resolved_at: str | None = None; outcome: int | None = None; source_count: int = 0
# ...the rest follow the TypeScript interfaces field for field.
```

## SQLite tables (apps/api/store/db.py)

`runs(id, kind, status, started_at, committed_at, cost_json, stages_json)` ·
`forecast_versions(forecast_id, version, run_id, ticker, p_yes, p_raw, band_lo, band_hi, reason, committed_at, PRIMARY KEY(forecast_id, version))` — insert only; a trigger raises on UPDATE/DELETE ·
`resolutions(forecast_id, resolved_at, outcome, stock_return, nifty_return)` ·
`sources(id, kind, title, publisher, domain, url, published_at, fetched_at, trust, trust_reason, sha256, text)` ·
`passages(id, source_id, page, text)` ·
`research(ticker, forecast_version, run_id, json)` ·
`feed(id, received_at, origin, json, trust)` ·
`shocks(id, feed_id, status, result_json, events_json)` ·
`positions(ticker, qty, avg_price)` · `trades(...)` · `equity(date, value, nifty)` ·
`llm_cache(key, response_json, created_at)` · `llm_calls(run_id, agent, ticker, input_tokens, output_tokens, inr, ms, cached)`.

## Additions made by the specs and logic docs (these are part of the contract)

Types
- `FeedItem.trust_reason: string` (the one-line reason next to the badge; `reasons[]` stays the per-check list).
- `FeedItem.burst?: { accounts: number; window_minutes: number; per_minute: number[] }` (copy-paste timeline, frame 13).
- `FeedItem.file?: { pages: number; bytes: number }` and `FeedItem.injection.visible_text?: string` (frame 14).
- `LedgerRow.name: string`; `LedgerRow.versions[].source_count: number` (frame 07, "+1 new").
- Source viewer response: `used_in[].agent: Agent | "research"`; `pages[].blocks[].kind: "heading" | "para"`.
- `Run.shock?: { id: string; title: string; outcome: ShockResult["outcome"]; stopped_at: ShockStep | null; stocks_rethought: number }` and `Run.log?: { at: string; text: string }[]` (frame 19; `log` only on `GET /api/runs/{id}`).
- `GET /health` also returns `paper_only: true` and `data_sources: { key: string; label: string; last_fetched_at: string | null; status: "ok" | "stale" | "fixture" | "down"; note: string | null }[]`.
- Single-language fields (`ShockDiff.why`, `ShockResult.judge_text`, `FeedItem.reasons[].text`, `Claim.text`, `Turn.text`) are English only. In Hindi mode the UI keeps them in English; only Explain (endpoint 20) and UI chrome are translated.

Endpoints and events
- `GET /api/feed?trust=` accepts a comma list (`trust=rejected,injection`).
- `GET /api/shock/{id}` returns 200 with `status: "running"` and `item` filled while the run is live.
- `POST /api/shock`: the 409 `shock_in_progress` body carries `shock_id`; a duplicate of an item already checked returns the earlier `shock_id`; 409 `run_in_progress` while a full run is writing forecasts.
- SSE `turn` typing form: `{ "ticker": "...", "state": "typing", "turn": { "id", "agent", "round" } }`, followed by the full `turn` with the same `id`.
- SSE `step` for `research` may carry `tickers: string[]` (the affected stocks).
- SSE `check.key` values: scan `hidden_text | instruction_pattern | zero_width | encoded_blob`; verify `official_source | exchange_filing | trusted_outlets | coordination | hype_words`.
- Every JSON response carries the header `X-Disclaimer: education-not-advice; paper-trades-only`.
- `?demo=1` on the web app enables preset replay safety (see `logic/market-shock.md`).

Error codes (all `{detail, code}`): `unknown_ticker` 404 · `no_run_yet` 404 · `run_in_progress` 409 · `shock_in_progress` 409 · `stale_forecast` 409 · `limit_position` / `limit_sector` / `drawdown_stop` 422 · `file_too_large` 413 · `unsupported_file` 415 (alias `file_type`) · `price_fetch_failed` 502 · `source_fetch_failed` 502 · `llm_unavailable` 503 · `llm_timeout` 504 · `explain_pending` 202. Client-only: `network`.

SQLite
- `forecast_versions` adds `question, source_count, base_date, base_close, nifty_base_close, resolves_on`.
- `trades` adds `status`; `llm_calls` adds `model, cache_read_tokens, usd`.
- New tables: `guardrail_events(at, kind, where_, text)` and `kv(key, value)`.

Environment (`apps/api/.env.example`): `DB_PATH`, `LLM_MODEL_CHEAP`, `RUN_BUDGET_INR`, `SHOCK_REPLAY`, `OFFICIAL_MIRROR_HOSTS`. Dependencies to add to `requirements.txt`: the LLM provider SDK, `pdfplumber` or `pypdf`, `python-multipart`.

Extra files named by the docs beyond the app map: web `src/lib/{format,consent,limits}.ts`, `src/hooks/{useAppState,useMediaQuery}.ts`, `src/components/shell/{MobileShell,TabBar}.tsx`; api `forecast/calibrate.py`, `explain/*.py`, `guardrails/isolation.py`, `agents/shock_prompts.py`, `scripts/{resolve,demo_reset}.py`.
