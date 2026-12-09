# 19-behind-scenes: Behind the scenes (engineering and cost)

Frame: screens/19-behind-scenes.html · Route: `/behind` · Size: 1440×900

## 1. Purpose
Show judges, in one screen, how the desk is built and what it costs to run. A first-time investor rarely opens this page. Judges and the team do.

- Requirement served: none of the 8 user-facing ones directly. It proves the other seven are real (agents ran, a checker ran, the scanner stopped a file before any model call).
- Scoring: engineering, "design, cost", 10% of the score. The page answers three questions a judge asks: how many model calls, how much money, how long. It also supports manipulation resistance (20%) by showing that the fake claim cost 3 calls and the trick PDF cost 0.
- It declares the model and the data sources, which the handbook asks for in the README. The same facts are read live from the API so the page cannot drift from the code.

## 2. Entry and exit
Arrive from:
- Sidebar "Behind the scenes" on any desktop frame.
- The sidebar "Last run" card (click) on any frame.
- The cost line on 12-shock-result-real, 13-shock-result-fake, 14-shock-result-injection ("23 calls · ₹9.40 · 38 s" links here).

Leave to:
- "Run all 40 again" starts a run and stays on this page in its running state (see States). When the run is done the user can go to 02-home.
- A row in "Last runs": `#7` goes to 07-report-card. A `shk_…` row goes to `/shock/:shockId` (12, 13 or 14 depending on outcome).
- The stock name above the timeline (HDFC Bank) opens a picker of the 40 tickers. Picking one redraws the timeline. It does not navigate.

## 3. Layout and components
Page file: `apps/web/src/pages/BehindScenes.tsx`. Screen components live in `apps/web/src/components/behind/`. Heights are fixed so nothing scrolls: 52 + 94 + 308 + 272 plus three 14px gaps = 768.

| Region | Size | Component | Props |
|---|---|---|---|
| Header | 1160×52 | inline in page | eyebrow, h1, `RunAgainButton` |
| Stat tiles | 6 × (183×94) | `behind/StatTile.tsx` | `label`, `value`, `unit?`, `sub`, `tone?: "plain" \| "accent"` |
| Agent timeline | 628×308 | `behind/AgentTimeline.tsx` | `ticker`, `stages: Run["stages"]`, `onPickTicker` |
| Last runs | 518×308 | `behind/RunsTable.tsx` | `runs: Run[]`, `onOpen(run)` |
| Model and data | 548×272 | `behind/DeclaredStack.tsx` | `model: {provider, model}`, `sources: DataSourceStatus[]`, `apiUp: boolean` |
| Run log | 598×272 | `behind/RunLog.tsx` | `lines: {at: string; text: string}[]`, `max = 7` |

Shared UI used: `ui/GuardrailLine`, `ui/Skeleton`, `ui/StateCard`, `ui/Toast`. Shell: `shell/AppShell` with `active="behind"`.

`AgentTimeline` is one inline SVG, 596×204, no chart library.
- Seven rows in fixed order: Research, Bull, Bear, Skeptic, Checker, Judge, Explain. Row pitch 24.5px, bar height 18px, corner radius 5.
- Label column is 104px wide. The plot is 470px wide and maps 0 to `total_ms` linearly.
- One bar per stage entry. A stage with `cached: true` is drawn with the soft fill, a 45° hatch pattern and a dashed outline. A fresh stage is a solid fill.
- Bull and Bear share a start time. A dashed coral box is drawn around both rows with the label "∥ side by side".
- Duration labels sit to the right of the bar. When the bar ends past 80% of the width the label moves to the left of the bar.
- Colours per agent: research `dost`, bull `bull`, bear `bear`, skeptic `skep`, checker `wait-deep`, judge `dost-deep`, explain `coral`.

## 4. Data
All endpoints are in `api-contract.md`.

| When | Endpoint | Fields → UI |
|---|---|---|
| On load | GET `/api/runs/latest` | `id` → "#7" in the h1 and tile label. `cost.llm_calls` → 412. `cost.input_tokens`, `cost.output_tokens` → "3.1M in", "+ 0.42M out". `cost.inr` → ₹186. `cost.usd` → "about $2.19". `cost.seconds` → "6 min 40 s". `cost.cache_hit_pct` → 61%. `cost.inr / stocks_total` → ₹4.65. |
| On load, then when the ticker changes | GET `/api/runs/{run_id}` | `stages` filtered by `ticker` → timeline bars (`agent`, `started_ms`, `ms`, `cached`, `calls`). `log` → run log (contract addition). |
| On load | GET `/api/runs?limit=10` | Rows for "Last runs": `kind`, `id`, `committed_at`, `cost.llm_calls`, `cost.inr`, `cost.seconds`, `status`, plus `shock` (contract addition) for the label, outcome and stop step. |
| On load, then every 30 s | GET `/health` | `llm.provider`, `llm.model` → model line. `status` → "API is up". `data_sources[]` (contract addition) → the four source cells. |
| On "Run all 40 again" | POST `/api/runs` | `202 {run_id}` → open the SSE stream. `409 run_in_progress` → toast, then attach to the running stream. |
| While a run is running | GET `/api/runs/{run_id}/events` (SSE) | `cost` → tiles tick up. `stage` → timeline bars grow for the picked ticker. `stock_done` → "n of 40" on the button. `done` → refetch everything. `error` → see States. |

Caching: use `useApi` with a 30 s stale time for `/api/runs*`. A finished run never changes, so `GET /api/runs/{id}` for a `done` run can be cached for the session.

Fields this screen needs that the contract does not have yet (listed again in the hand-off report):
- `GET /health` → `data_sources: { key: "prices" | "filings" | "rbi" | "news"; label: string; last_fetched_at: string | null; status: "fresh" | "delayed" | "stale" | "down"; note: string | null }[]`
- `Run.shock?: { id: string; title: string; outcome: ShockResult["outcome"]; stopped_at: ShockStep | null; stocks_rethought: number }` on `kind: "shock"` rows.
- `Run.log?: { at: string; text: string }[]` on `GET /api/runs/{run_id}` (last 50 lines).

## 5. Logic
Shared rules are in `logic/pipeline.md` (scheduler, concurrency, cache) and `logic/market-shock.md` (why a stopped shock costs so little). This screen only formats.

1. Cost per stock = `cost.inr / stocks_total`, two decimals: 186 / 40 = 4.65. If `stocks_total` is 0 show "n/a".
2. Tokens: show millions with one decimal at or above 1M (3.1M) and two decimals below it (0.42M). Below 10,000 show the plain number with Indian grouping.
3. Time: `cost.seconds` under 60 → "38 s". Otherwise "6 min 40 s". Never show decimals above 10 s.
4. Rupees: under ₹10 show two decimals (₹9.40, ₹0.60). ₹0 is shown as "₹0". Otherwise round to whole rupees (₹186). Use `Intl.NumberFormat("en-IN")`.
5. Cache hit: show `cost.cache_hit_pct` rounded to a whole number. Do not recompute it on the client. The definition lives in `logic/pipeline.md`: calls answered from `llm_cache` divided by all calls asked for.
6. Timeline total = max over the ticker's stages of `started_ms + ms`. "Saved by running side by side" = sum of all stage `ms` minus the total. For HDFCBANK: 47.8 s of agent time, 41.0 s on the clock, 6.8 s saved.
7. A stage is "side by side" with another when their time ranges overlap by more than 200 ms. Only Bull and Bear should ever match. If others match, still draw the box: it means the scheduler changed.
8. Sample stages for HDFCBANK, used in the frame (ms from the stock's start):

| agent | started_ms | ms | calls | cached |
|---|---|---|---|---|
| research (read sources) | 0 | 4,200 | 2 | true |
| research (pull out claims) | 4,200 | 7,600 | 1 | false |
| bull | 11,800 | 6,800 | 1 | false |
| bear | 11,800 | 7,600 | 1 | false |
| skeptic | 19,400 | 5,500 | 1 | false |
| verifier (shown as "Checker") | 24,900 | 2,000 | 1 | true |
| verifier | 26,900 | 4,400 | 1 | false |
| judge | 31,300 | 4,800 | 1 | false |
| explainer EN | 36,100 | 3,100 | 1 | false |
| explainer HI | 39,200 | 1,800 | 1 | true |

9. "Last runs" order: oldest at the top, newest at the bottom, so the story reads down the page (full run, then the three shocks). Show at most 4 rows. The row label comes from `kind` and `shock.title`. The second line comes from `status` and `shock.outcome`:
   - full, done → "✓ Done · 40 of 40 stocks"
   - shock, `changed` → "✓ Real · 4 stocks re-thought"
   - shock, `rejected` → "✕ Stopped at “Is it real?” · nothing changed"
   - shock, `quarantined` → "⚠ Stopped at Scan · no model saw the file"
   - shock, `held` → "⏳ Not confirmed yet · nothing changed"
10. The Time cell shows `cost.seconds` formatted. In the frame the two stopped shocks show "stopped early" because the canonical data gives no time for them. In the build, always show the real seconds.
11. The model line must come from `/health`, never from a constant in the web app. If the env var changes, the page changes.
12. Data source status word: `fresh` → "✓ Fresh". `delayed` → "⏳ Delayed 15 min" (prices are always delayed, this is normal). `stale` → "⚠ Old" (last fetch older than 30 min in market hours). `down` → "✕ Not reachable".

## 6. States
The cross-screen reference is `specs/20-states.md`. For this screen:

| State | What shows |
|---|---|
| Loading | Six tiles as `.sk` blocks, timeline card with 7 skeleton rows, table with 4 skeleton rows. Header and button render at once. |
| Empty (no run yet, `404 no_run_yet`) | Tiles show "0". Timeline and log are replaced by one `StateCard kind="empty"`: "No research yet. Start the first run." The button label becomes "Start the first run". Model and data card still shows. |
| Running | Button is disabled and reads "Running… 12 of 40". Tiles tick from the SSE `cost` event. Timeline shows the picked ticker's stages as they arrive, with the active bar pulsing at the right edge. Log appends lines and keeps the last 7. |
| Partial (`status: "partial"`) | A coral banner above the tiles: "We couldn’t finish ITC. The other 39 are fine." with "Retry ITC" (POST `/api/runs` with `{tickers:["ITC"]}`). Tiles show the partial totals. |
| Error loading a run | `StateCard kind="error"` in place of the timeline and table, with Retry. Model and data card is independent and still loads. |
| Ticker has no stages | Timeline card shows "No timeline saved for this stock in run #7." |
| API down | Model card shows "✕ API not reachable" in place of "API is up". The rest shows the last cached values with an "old" tag. Button disabled. |
| Stale source | The cell's status word turns to "⚠ Old". No page-level banner here: the top bar already carries it. |

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Primary button | POST `/api/runs` after a confirm dialog | "Run all 40 again" | "सभी 40 फिर से चलाएँ" |
| Confirm dialog | Confirm or cancel | "Run all 40 stocks again? About 7 minutes, about ₹186." · "Yes, run" · "Not now" | "सभी 40 शेयर फिर से चलाएँ? लगभग 7 मिनट, लगभग ₹186।" · "हाँ, चलाएँ" · "अभी नहीं" |
| Button while running | none | "Running… 12 of 40" | "चल रहा है… 40 में से 12" |
| Timeline stock name | opens ticker picker | "How one stock moved through the team" | "एक शेयर टीम से कैसे गुज़रा" |
| Legend | none | "Fresh call" · "From cache" · "Bull and Bear side by side: saves 6.8 s" | "नया कॉल" · "कैश से" · "बुल और बेयर साथ-साथ: 6.8 से बचे" |
| Runs table row | opens the run | "Last runs" | "पिछले रन" |
| Tile labels | none | "Model calls" · "Tokens" · "Cost of run #7" · "Time taken" · "Cache hit" · "Cost per stock" | "मॉडल कॉल" · "टोकन" · "रन #7 का ख़र्च" · "लगा समय" · "कैश हिट" · "प्रति शेयर ख़र्च" |
| Model card | none | "The model and the data we declare" · "Configurable, declared in the README." | "मॉडल और डेटा, जो हम बताते हैं" · "बदला जा सकता है, README में लिखा है।" |
| Run log | none, text is selectable | "Run log" | "रन लॉग" |

Agent names, ticker symbols, ids (`shk_0003`, `F-0281`) and the model id are not translated. The log is always English.

## 8. Guardrails
- One `GuardrailLine` under the run log, because the log prints a forecast number: "The 62 in the log is a chance, not a promise. Education, not investment advice."
- The shell footer shows the full disclosure as on every frame.
- This screen never ranks stocks and never shows a price move next to a cost, so cost cannot read as "money made".
- Do not call cost "investment" or "spend on trades". It is the cost of model calls.
- The run-again confirm states the rupee cost before the user commits.
- Never print the API key or any part of it. `/health` only returns `api_key_set`.

## 9. Accessibility and projector
- Tile numbers are 30px, labels 11.5px bold caps, sub lines 13px. Table numbers are 15px. Log text is 12.5px mono on ink with 21px line height (contrast above 12:1).
- Cached is never colour alone: hatch plus dashed outline plus the legend words.
- Run outcome is never colour alone: icon plus words in every row.
- The SVG has `role="img"` and an `aria-label` that reads the seven durations and the total. Under it, render a visually hidden table of the same stages for screen readers.
- The runs table is a real `<table>` with `<th scope="col">`. Rows are focusable links (Enter opens).
- Tab order: Run again, ticker picker, table rows.
- Reduced motion: no pulsing bar, tiles update without count-up.

## 10. Build notes
Web, in order:
1. `src/pages/BehindScenes.tsx` with `useApi` calls for `/api/runs/latest`, `/api/runs?limit=10`, `/health`.
2. `components/behind/StatTile.tsx`, `RunsTable.tsx`, `DeclaredStack.tsx` (static first).
3. `components/behind/AgentTimeline.tsx` from `GET /api/runs/{id}` stages.
4. `components/behind/RunLog.tsx`.
5. Wire "Run all 40 again" to POST `/api/runs` and `useSSE`.
6. Add the route `/behind` in `src/main.tsx` and formatters `fmtInr`, `fmtTokens`, `fmtDuration` in `src/lib/format.ts`.

API:
- `routers/runs.py`: the three GET routes and POST. `stages` and `log` come from the `llm_calls` table and an in-memory ring buffer per run that is saved to `runs.stages_json` at commit.
- `llm.py`: every call goes through one wrapper that writes a row to `llm_calls` (agent, ticker, tokens, inr, ms, cached). This wrapper is the only source of the numbers on this page.
- `main.py`: extend `/health` with `data_sources`, each fed by a `last_fetched_at` that `data/{prices,filings,rbi,news}.py` update on success.
- Price table for rupee cost lives in `llm.py` as a dict per model (input and output price per million tokens, USD) and one `USD_INR` env value. Declare both in the README.

Shortcuts allowed: the ticker picker can be a plain `<select>`. The log can be the last 50 lines kept in memory. "Last runs" can skip pagination. Stub: none of the numbers. If the wrapper is not ready, show "n/a", not a made-up figure.

## 11. Done when
- [ ] `/behind` loads with no scroll at 1440×900.
- [ ] After a full run, the six tiles match the `runs` row in SQLite for that run (calls, tokens, ₹, seconds, cache hit), and cost per stock equals cost ÷ 40.
- [ ] The model line changes when `LLM_MODEL` is changed and the API restarted.
- [ ] The timeline for HDFCBANK shows seven rows, Bull and Bear start at the same x, and at least one hatched segment appears on a second run (cache warm).
- [ ] Running the three shock presets adds three rows: the rate hike with more than 0 calls, the fake claim with a few calls and "Stopped at “Is it real?”", the trick PDF with exactly 0 calls and ₹0.
- [ ] "Run all 40 again" asks for confirmation with the cost, then the button counts "n of 40" and the tiles tick.
- [ ] Clicking it twice does not start two runs (409 handled).
- [ ] Killing the API shows "API not reachable" and disables the button.
- [ ] Each data source cell shows a time and a status word.

## 12. Demo line
"Run #7 read 40 companies with 412 model calls for ₹186, about ₹4.65 a stock, in under 7 minutes. The trick PDF cost nothing at all: our scanner stopped it before any model saw it."
