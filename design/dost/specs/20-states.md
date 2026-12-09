# 20-states: State sheet (empty, loading, error, stale, market closed, API down)

Frame: screens/20-states.html · Route: n/a (reference sheet, states of every route) · Size: 1440×900

## 1. Purpose
This is the cross-screen states reference. Every other spec points here for the six states so they look and read the same everywhere.

- User need: a first-time investor must always know whether a number is fresh, old, missing or still being worked out. A blank card or a spinner with no words reads as "broken" on a projector.
- Requirement served: 7 (explain simply) and 8 (guardrails). An old price is labelled old. A failed stock shows no number at all, never a guess.
- Scoring: explainability and UX (15%), engineering (10%). It also protects the live Market Shock demo: if the network drops on stage, the app keeps showing the last committed forecasts and says what still works.

## 2. Entry and exit
Nobody navigates to this sheet. Each tile is a state that a real screen enters by itself.

| Tile | Entered when | Leaves to |
|---|---|---|
| 1 Empty | `GET /api/runs/latest` returns `404 no_run_yet` | "Start the first run" → Loading, then 02-home |
| 2 Loading | a run has `status: "running"` (after POST `/api/runs`, or found running on load) | `done` → 02-home. "Show the 12 that are ready" → 02-home with partial rows |
| 3 Error | SSE `error` with a `ticker`, or run `status: "partial"` | "Retry ITC" → Loading for one stock. "See the 39" → 02-home |
| 4 Stale data | `MarketStrip.stale === true` | "Refresh prices" → normal when a fetch succeeds |
| 5 Market closed | `MarketStrip.market_open === false` | "See today’s 40 chances" → 02-home list. Clears at 09:15 IST by itself |
| 6 API down | a fetch throws, or `/health` fails twice in a row | "Try again" or auto-retry → the screen the user was on |

## 3. Layout and components
The sheet is a header (52px) and a 3×2 grid of tiles, each 378×346 with 12px gaps. A tile has a label row (state name and its `kind`) and a mock area that is the real `StateCard` at its "panel" size.

One component draws all six: `apps/web/src/components/ui/StateCard.tsx`.

```ts
export type StateKind = "empty" | "loading" | "error" | "stale" | "closed" | "offline";

export interface StateAction { label: string; onClick: () => void; busy?: boolean; icon?: "refresh" | "play" | "chev" }

export interface StateCardProps {
  kind: StateKind;
  title: string;                         // one or two short sentences
  body?: string;                         // one plain sentence of detail
  code?: string;                         // API error code, shown small in mono (error only)
  progress?: { done: number; total: number; now?: string };   // loading only: "12 of 40", "Reliance · Bear is writing"
  works?: string;                        // offline only: "Still works from this device: …"
  paused?: string;                       // offline only: "Paused: …"
  action?: StateAction;                  // primary button
  secondary?: StateAction;               // optional second button
  retryInSeconds?: number;               // offline only: countdown text
  size?: "panel" | "inline" | "banner";  // panel = fills a card, inline = one row inside a list, banner = strip above content
  children?: React.ReactNode;            // e.g. skeleton rows, or a sample row with an "old prices" tag
}
```

Look per kind (tokens from `tokens.css`):

| kind | Surface | Icon (sprite) | Primary button | ARIA |
|---|---|---|---|---|
| empty | `bg-cream border-line` | 4 agent avatars | `.btn-go` | none |
| loading | `bg-cream border-line`, `.meter` + `.sk` rows | active agent avatar + `.typing` | `.btn-sec` | `aria-busy="true"`, `role="progressbar"` on the meter |
| error | `bg-bear-soft` | `#i-warn` on `bg-bear` | `.btn-pri` | `role="alert"` |
| stale | banner `bg-skep-soft`, text `skep-deep` | `#i-clock` on `bg-skep` | `.btn-sec` | `role="status"` |
| closed | `bg-dost-soft` | `#i-moon` on `bg-dost-deep` | `.btn-pri` | `role="status"` |
| offline | `bg-wait-soft` | `#i-wifi-off` on `bg-wait-deep` | `.btn-pri` | `role="alert"` |

Related pieces: `ui/Skeleton.tsx` (`<Skeleton w h />`, the `.sk` class), `ui/Toast.tsx` for one-off failures of a button press, `shell/TopBar.tsx` which owns the stale and closed words in the market strip.

## 4. Data
Endpoints are in `api-contract.md`. The states are derived, in this order of priority: offline, empty, loading, error, stale, closed.

| Signal | Source | State |
|---|---|---|
| fetch throws (network) or `/health` fails twice | `useApi` | offline |
| `404 {code:"no_run_yet"}` | GET `/api/runs/latest` | empty |
| `Run.status === "running"` or `"queued"` | GET `/api/runs/latest`, SSE `/api/runs/{id}/events` | loading |
| `Run.status === "partial"` or SSE `error` with `ticker` | same | error (partial) |
| `MarketStrip.stale === true` | GET `/api/market`, polled every 60 s by `useMarket` | stale |
| `MarketStrip.market_open === false` | same | closed |

Error body shape is always `{"detail": "plain sentence", "code": "..."}`. `src/api.ts` throws `ApiError { status, code, detail }`. The codes and what the client does with each:

| code | HTTP | Raised by | UI state | Copy (EN) | Retry |
|---|---|---|---|---|---|
| `network` (client only) | none | fetch threw or timed out after 15 s | offline | "We can’t reach the research desk right now." | auto, backoff |
| `no_run_yet` | 404 | `/api/runs/latest`, `/api/forecasts` | empty | "No research yet. Start the first run." | none |
| `run_in_progress` | 409 | POST `/api/runs` | loading (attach to the running run) | toast "A run is already going. Showing it." | none |
| `shock_in_progress` | 409 | POST `/api/shock` | loading on 11 | toast "One check at a time. Showing the one in progress." | none |
| `llm_timeout` | SSE `error` | run or shock pipeline | error, per stock | "We couldn’t finish ITC. The other 39 are fine." | manual |
| `llm_unavailable` | 503 or SSE `error` | `llm.py` (no key, provider down, rate limit) | error, whole run | "Our AI model is not answering. Nothing was changed." | manual |
| `price_fetch_failed` | 502 | `/prices/{ticker}`, pipeline | stale | "Prices are 47 minutes old" | auto, 60 s |
| `source_fetch_failed` | SSE `error` | `data/{filings,rbi,news}.py` | error, per stock | "We couldn’t read the filings for ITC." | manual |
| `unknown_ticker` | 404 | `/api/research/{ticker}`, `/api/explain/{ticker}` | empty | "We only cover 40 large NSE stocks. This is not one of them." | none |
| `explain_pending` | 202 | `/api/explain/{ticker}?lang=hi` | loading (inline) | "Hindi is on its way. Showing English for now." | auto, 3 s, 10 tries |
| `limit_position`, `limit_sector`, `drawdown_stop` | 422 | POST `/api/portfolio/paper-trades` | not a state: inline message on 04 | from `detail`, plus "The most we would allow is 10%." | none |
| `file_too_large`, `file_type` | 413, 415 | POST `/api/shock` | not a state: inline message on 09 | "PDFs up to 5 MB only." | none |
| anything else, 5xx | 500 | any | error | "Something went wrong on our side. Nothing was changed." | manual |

`no_run_yet`, `llm_unavailable`, `source_fetch_failed`, `file_too_large` and `file_type` are named here and are not yet in `api-contract.md` (contract additions).

## 5. Logic
1. One hook owns the cross-screen state: `apps/web/src/hooks/useAppState.ts` (new) returns `{ offline, noRun, run, market }` from `useApi` and `useMarket`. `AppShell` reads it once. Pages read it from context. Pages do not each invent their own checks.
2. Priority when several apply: offline > empty > loading > error > stale > closed. Stale and closed are banners that can sit on top of normal content. The other four replace content.
3. Stale rule (server side, `routers/market.py`): `stale = market_open and (now - last_good_fetch) > 30 min`. Minutes shown = `floor((now - as_of) / 60 s)`. Outside market hours prices are never stale: they are the close.
4. Closed rule: `market_open` is false outside 09:15 to 15:30 IST, Monday to Friday, and on NSE holidays (a hard-coded 2026 to 2027 list in `data/universe.py` is enough). Next open time is computed on the client from the same list.
5. Stale never hides a forecast. The forecast was committed with its own timestamp and stays valid. Only the price and day change get the "old prices" tag (`ReceiptChip`-sized amber `.cs` with the clock icon).
6. A failed stock shows no chance for the current run. It does not fall back to the previous run's number on Home. On 03, 04 and 17 the previous research may be shown with `Research.status = "stale"` and the tag "from run #6".
7. Retry and backoff (`src/api.ts`, `useApi`):
   - GET requests: on `network` or 5xx, retry after 1 s, 2 s, 4 s, 8 s, then every 15 s. Stop after 5 minutes and wait for a click. Show the countdown ("Trying by itself in 8 s") only in the offline card.
   - POST requests are never retried automatically. A failed POST shows a toast with a "Try again" action.
   - `409` is not an error: attach to the run or shock in progress.
   - SSE: on disconnect, reconnect after 1 s, 2 s, 4 s, max 3 tries, then fall back to polling `GET /api/runs/{id}` or `GET /api/shock/{id}` every 2 s. The server replays past events on reconnect, so the client must de-duplicate by event index.
   - "Retry ITC" = POST `/api/runs` with `{ "tickers": ["ITC"] }`. One click, button shows busy, no auto-repeat.
8. Offline cache: `useApi` writes every successful GET to `sessionStorage` under `dost:cache:<path>` with a timestamp. When offline, pages render from it and add an "as of 15:30" tag. Nothing that changes data (runs, shocks, paper trades) is enabled offline.
9. Loading threshold: show skeletons only after 200 ms, and keep them at least 400 ms, to avoid a flash.
10. Progress text comes from SSE: `stock_done` count → "12 of 40". The last `stage` event with `state: "start"` → "Now: Reliance · Bear is writing".

## 6. States
What each screen shows in each state. "Normal + banner" means the content stays and a `StateCard size="banner"` sits above it.

| Screen | Empty | Loading | Error | Stale data | Market closed | API down |
|---|---|---|---|---|---|---|
| 02 Home | Panel: "No research yet. Start the first run." in place of the ranked list. Mood card still shows. | Progress panel "The team is reading… 12 of 40". Finished rows appear as they land, the rest are skeleton rows. | Failed stock row at the bottom: "We couldn’t finish ITC" with Retry. Other 39 normal. | Normal + amber banner. Each price gets "old prices". Chances unchanged. | Normal. Top bar and mood card say "market closed · 15:30 close". | Cached list with "as of 15:30" tag + offline banner. "Run" disabled. |
| 03/04 Research | "We haven’t researched HDFC Bank yet." with "Research this stock". | Skeleton for findings. Chat bubbles stream in (typing dots). Verdict tab shows "The Judge is deciding…". | Panel: "We couldn’t finish HDFC Bank." + code + Retry. If an older run exists, show it tagged "from run #6". | Price in the header tagged "old prices". Claims and chance unchanged. | Normal. "Add to practice portfolio" still works: paper fills use the close. | Cached research if opened before, else offline panel. Add-to-portfolio disabled. |
| 07 Report card | "No forecasts saved yet." Table header stays, 0 rows. Backtest chart still shows (static). | 8 skeleton rows. Summary strip skeleton. | Ledger failed to load: error panel with Retry. Downloads disabled. | Not shown (no live prices on this screen). | Normal. | Cached rows with "as of" tag. Downloads disabled. |
| 08 News check | "Nothing to check yet. Paste something below." Composer stays. | 4 skeleton feed cards. | Feed failed: error panel with Retry. Composer stays usable. | Banner: "News feed is 47 minutes old." | Normal (news does not stop at 15:30). | Cached feed + offline banner. "Check" disabled. |
| 10–14 Market Shock | 10 is the empty state of this flow: 3 quick-picks + composer. With no run yet: "Run the 40 first, then shock them." | 11 is the loading state: 7 steps with sub-checks. | A step fails for a system reason (`llm_timeout`): the step turns `warn`, later steps are skipped, and the card says "We stopped. Nothing was changed. The 15:30 forecasts stand." + "Try again". This is different from 13 and 14, which are correct results, not errors. | Banner on 10. A shock still runs: it reads fresh sources itself. | Normal. Diffs are written to the ledger. Paper position changes fill at the close. | Offline panel on 10. On 11, SSE reconnect rule (Logic 7). If it never returns: "We lost the connection. The check keeps running on the server." + "Check again". |
| 15 Portfolio | "No practice positions yet. Start with ₹10,00,000 of practice money." Limits show 0%. | Skeleton for value, meters and holdings. Backtest panel loads separately. | Error panel for the live book. Backtest panel still shows. | Value tagged "at old prices". Meters unchanged. | Normal: "Value at the 15:30 close". | Cached value with "as of" tag. No trades. |
| 17 Explain | "Pick a stock to explain." with the top 5 as chips. | 3 skeleton lines. Listen disabled. Hindi pending → English card + "Hindi is on its way". | "We couldn’t write this one. The research is still on the Research page." + Retry. | Not shown. | Normal. | Cached card. Listen still works (Web Speech is on the device). |

Edge cases:
- Run finished with 0 of 40 (provider down): treat as error for the whole run, not as empty. Copy: "Our AI model is not answering. Nothing was changed."
- Stale and closed can never be true together (Logic 3).
- Offline during a running shock on the projector: never clear the before numbers. Keep the last good screen and add the banner.
- Clock skew: use the server's `as_of`, not the device clock, for "47 minutes old".

## 7. Interactions and copy
| Tile | Element | EN | HI |
|---|---|---|---|
| Empty | title | "No research yet. Start the first run." | "अभी कोई रिसर्च नहीं है। पहला रन शुरू करें।" |
| Empty | body | "The team reads filings, prices and news for all 40 stocks. About 7 minutes, about ₹186." | "टीम सभी 40 शेयरों की फ़ाइलिंग, भाव और ख़बरें पढ़ती है। लगभग 7 मिनट, लगभग ₹186।" |
| Empty | button → POST `/api/runs` | "Start the first run" | "पहला रन शुरू करें" |
| Loading | title | "The team is reading… 12 of 40" | "टीम पढ़ रही है… 40 में से 12" |
| Loading | now line | "Now: Reliance · Bear is writing" | "अभी: Reliance · बेयर लिख रहा है" |
| Loading | button → show finished rows | "Show the 12 that are ready" | "जो 12 तैयार हैं, दिखाएँ" |
| Error | title | "We couldn’t finish ITC. The other 39 are fine." | "हम ITC पूरा नहीं कर पाए। बाक़ी 39 ठीक हैं।" |
| Error | body | "The model took too long on the Judge step. ITC shows no new chance until it finishes. Nothing was guessed." | "जज वाले चरण में मॉडल को बहुत समय लगा। पूरा होने तक ITC का नया अनुमान नहीं दिखेगा। कुछ भी अंदाज़े से नहीं भरा गया।" |
| Error | buttons | "Retry ITC" · "See the 39" | "ITC फिर से चलाएँ" · "39 देखें" |
| Stale | banner | "Prices are 47 minutes old" · "Last good fetch 14:43 IST. We try again every minute." | "भाव 47 मिनट पुराने हैं" · "आख़िरी सही भाव 14:43 IST का। हम हर मिनट फिर कोशिश करते हैं।" |
| Stale | tag | "old prices" | "पुराने भाव" |
| Stale | button → refetch `/api/market` | "Refresh prices" | "भाव ताज़ा करें" |
| Closed | title | "Market is closed. Showing the 15:30 close." | "बाज़ार बंद है। 15:30 का बंद भाव दिखा रहे हैं।" |
| Closed | body | "Opens Thu 10 Dec at 09:15 IST. Today’s 40 chances stay as they are until the next run." | "गुरु 10 दिसं, 09:15 IST पर खुलेगा। अगले रन तक आज के 40 अनुमान वैसे ही रहेंगे।" |
| Closed | button | "See today’s 40 chances" | "आज के 40 अनुमान देखें" |
| API down | title | "We can’t reach the research desk right now." | "अभी हम रिसर्च डेस्क तक नहीं पहुँच पा रहे हैं।" |
| API down | works | "Still works from this device: the 15:30 chances, and the receipts and Explain cards you already opened." | "इस डिवाइस से अभी भी चलेगा: 15:30 के अनुमान, और जो रसीदें व आसान-भाषा कार्ड आप खोल चुके हैं।" |
| API down | paused | "Paused: new runs, Market Shock, practice trades." | "रुका हुआ: नए रन, मार्केट शॉक, अभ्यास सौदे।" |
| API down | button, countdown | "Try again" · "Trying by itself in 8 s" | "फिर कोशिश करें" · "8 सेकंड में अपने-आप कोशिश होगी" |

All strings live in `src/i18n/{en,hi}.ts` under `state.*` with `{ticker}`, `{done}`, `{total}`, `{minutes}`, `{time}` placeholders.

## 8. Guardrails
- A state card never contains a made-up or carried-over number presented as current. Missing is shown as missing.
- Wherever a forecast still shows inside a state (the stale tile), the `GuardrailLine` shows with it: "The chance still stands. Only the price may have moved. A chance, not a promise."
- Error copy never blames the user and never promises a time ("back in a minute"). It says what happened, what is safe, and what to press.
- No state suggests acting on the market ("prices are old, act fast" is banned). Closed-market copy is neutral.
- Stopped shocks (13, 14) are results, not errors. Do not style them with the error card.
- The shell footer disclosure stays visible in every state, including offline.

## 9. Accessibility and projector
- Titles are 18 to 19px bold, bodies 13.5px, buttons 44px high with 15px labels. On a real screen at "panel" size the title may go up to 22px.
- Every state has an icon and words. Colour is a third signal only: red soft for error, amber for stale, indigo for closed, grey for offline.
- `role="alert"` for error and offline (announced at once). `role="status"` for stale and closed (polite). Loading sets `aria-busy` on the region and a labelled progress bar.
- Focus moves to the primary button when an error or offline panel replaces content. It does not move for banners.
- Skeleton shimmer and typing dots stop under `prefers-reduced-motion`. The progress text still updates.
- Countdown text updates once a second but is `aria-live="off"` so it does not spam a screen reader.

## 10. Build notes
Web:
1. `src/components/ui/StateCard.tsx` and `Skeleton.tsx` first. Every page needs them.
2. `src/api.ts`: add `ApiError`, the 15 s timeout, JSON error parsing, and the `sessionStorage` cache write.
3. `src/hooks/useApi.ts`: states `idle | loading | ready | error`, the backoff schedule, and `fromCache: boolean`.
4. `src/hooks/useAppState.ts` and a context in `shell/AppShell.tsx`. `TopBar` renders the stale and closed words. `AppShell` renders the offline banner above `<main>`.
5. Add `state.*` strings to `src/i18n/en.ts` and `hi.ts`.
6. A dev-only route `/states` that renders this sheet from the real component is useful for checking. Keep it out of the sidebar.

API:
- One exception handler in `apps/api/main.py` that turns any `AppError(code, detail, status)` into the JSON shape. Define the codes as constants in `apps/api/models.py`.
- `routers/market.py` computes `stale` and `market_open`. `routers/runs.py` returns `404 no_run_yet` and marks a run `partial` when any stock fails.
- Pipeline (`agents/orchestrator.py`): one failed stock must not fail the run. Catch per stock, emit SSE `error` with the ticker, carry on.

Shortcuts allowed: holiday list hard-coded. Offline cache in `sessionStorage` only. No service worker. To check states by hand, support `?state=empty|loading|error|stale|closed|offline` in dev builds, which forces `useAppState`.

## 11. Done when
- [ ] With a fresh database, Home shows "No research yet. Start the first run." and the button starts a run.
- [ ] During a run, Home shows "The team is reading… n of 40" and n goes up without a reload.
- [ ] Forcing one ticker to fail (for example a bad symbol in dev) ends the run as partial, Home shows "We couldn’t finish X. The other 39 are fine.", and Retry runs only that stock.
- [ ] Blocking the price fetch for 31 minutes in market hours (or forcing `stale`) shows the amber banner and "old prices" tags, and every chance is still visible.
- [ ] After 15:30 IST the top bar and Home say the market is closed and show the close.
- [ ] Stopping the API shows the offline card within 15 s, the last list stays on screen with an "as of" tag, and the run and shock buttons are disabled.
- [ ] Starting the API again clears the offline card by itself within 15 s.
- [ ] Each of the seven screen rows in the States table has been opened with `?state=` for all six states and nothing is blank.
- [ ] Hindi toggle changes every state string.

## 12. Demo line
"If one company fails, the other 39 still stand and we say so in plain words. If prices are old, we label them old. We never fill a gap with a guess."
