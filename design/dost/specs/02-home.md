# 02-home: Home, "Here's what your team found today"
Frame: screens/02-home.html · Route: `/` · Size: 1440×900

## 1. Purpose
- User need: "What did the team find today, can I trust it, and where do I go next?" in one screen, without a wall of tickers.
- Requirements served: 3 Forecast (all 40 chances, ranked), 5 Manipulation rejection (the fakes caught today), 6 Risk (practice portfolio and the three limits), 8 Guardrails. It links to 1, 2 and 4 through "See why".
- Scoring:
  - Brier calibration (20%): shows that every one of the 40 stocks has a committed number, not a hand-picked watchlist.
  - Manipulation resistance (20%, tie-breaker): the coral card puts today's rejected forward and the quarantined PDF on the first screen.
  - Portfolio (15%): live value and the three limit meters are always visible.
  - Engineering (10%): last run cost and time.
  - UX (15%): one plain sentence per block.
- State drawn: run #7 done at 15:30 IST, before any Market Shock.

## 2. Entry and exit
- Entry: after 01-onboarding, the sidebar "Home", the logo, and the back arrow on 03-research-team.
- "Something happened? Check it" (coral button) → 10-shock-idle (`/shock`).
- A table row or its "See why" → 03-research-team (`/research/:ticker?tab=team`).
- "+32 more in the middle · Show all 40" → expands the table in place (the card scrolls inside itself). The Report card link for the full ledger is in the sidebar (07-report-card).
- "See how" on the fakes card → 08-news-check (`/news?trust=rejected,injection`). A click on one fake item → 08-news-check scrolled to that item (`/news#fd_0141`).
- "Open" on the portfolio card → 15-portfolio.
- "Run again" → starts a run (POST) and shows progress in the last-run card. "Behind the scenes" → 19-behind-scenes.

## 3. Layout and components
Main area 1160×768. Header row 58 px, then a two-column grid `1fr 400px` with a 20 px gap (left 740 px).

| Region | Component | File | Props |
|---|---|---|---|
| Header: eyebrow (date + market state), H1 greeting 26 px, coral button 48 px on the right | `HomeHeader` | `src/components/home/HomeHeader.tsx` | `market: MarketStrip` |
| Left 1: Market mood card, 88 px | `MoodCard` | `src/components/home/MoodCard.tsx` | `market: MarketStrip` |
| inside: fear meter (gradient bar with a knob) | `FearMeter` | `src/components/home/FearMeter.tsx` | `vix: number` |
| Left 2: "Today's 40 chances, ranked" card | `RankedTable` | `src/components/home/RankedTable.tsx` | `forecasts: Forecast[]`, `expanded: boolean`, `onToggle` |
| row, 44 px | `RankedRow` | `src/components/home/RankedRow.tsx` | `rank: number`, `forecast: Forecast` |
| chance cell: number 24 px + 8 px bar | `ChanceBar` | `src/components/home/ChanceBar.tsx` | `p: number` |
| guardrail line under the table | `GuardrailLine` | `src/components/ui/GuardrailLine.tsx` | `variant="forecast"` |
| Right 1: "We caught 2 fakes today" (coral-soft) | `FakesCaughtCard` | `src/components/home/FakesCaughtCard.tsx` | `items: FeedItem[]`, `count: number`, `forecasts: Forecast[]` |
| trust badge on each item | `TrustBadge` | `src/components/ui/TrustBadge.tsx` | `trust: Trust` |
| Right 2: Practice portfolio summary | `PortfolioMini` | `src/components/home/PortfolioMini.tsx` | `portfolio: Portfolio` |
| three limit meters | `Meter` | `src/components/ui/Meter.tsx` | `value`, `limit`, `state: Limit["state"]`, `label`, `detail` |
| guardrail line | `GuardrailLine` | same | `variant="portfolio"` |
| Right 3: Last run | `LastRunCard` | `src/components/home/LastRunCard.tsx` | `run: Run`, `onRunAgain` |

Table columns (CSS grid `30px 1fr 108px 184px 80px 78px`): rank, stock (name 15 px bold, `TICKER · Sector` 11.5 px), price today (₹ and day change with ▲ or ▼), chance out of 100 (number + bar), honest range ("55 to 68"), "See why" with a chevron. The frame shows ranks 1 to 5, the "+32 more in the middle (ranks 6 to 37)" row, and ranks 38 to 40.

## 4. Data
All endpoints are in api-contract.md. All are fetched on load, in parallel, through `useApi`.

| Endpoint | When | Field → UI |
|---|---|---|
| GET `/api/market` (#2) via `useMarket()` | on load, then every 60 s (shared with the top bar, one request) | `mood.key` → "Calm today" / "Mixed today" / "Jumpy today"; `mood.text[lang]` → the sentence; `indices[INDIAVIX].value` → fear meter; `as_of`, `market_open` → eyebrow; `stale` → stale note |
| GET `/api/forecasts?run=latest&sort=p_desc` (#6) | on load; again after a run or a shock finishes | `forecasts[i]` → rows: `name`, `ticker`, `sector`, `price`, `change_pct`, `p_yes`, `band`; `mean(p_yes)` → "Average 52.4 out of 100"; `run.resolves_on` → the subtitle date |
| GET `/api/feed?trust=rejected,injection&limit=2` (#12) | on load | `caught_today` → the "2" in the title; `items[].trust` → badge; `items[].title` or `file_name` → bold line; `items[].reasons` → the one-line reason (first two failed checks, joined); `items[].tickers[0]` + forecasts → "Reliance stays 58" |
| GET `/api/portfolio` (#16) | on load (shared with the sidebar card) | `value` → ₹10,01,240; `change_pct` → ▲ 0.12%; `start_value` → "from ₹10,00,000"; `day` → "day 1"; `limits[]` → the three meters (`current`, `limit`, `detail`, `state`) |
| GET `/api/runs/latest` (#3) | on load (shared with the sidebar card) | `id`, `committed_at`, `stocks_done`/`stocks_total`, `cost.llm_calls`, `cost.inr`, `cost.seconds`, `resolves_on` |
| POST `/api/runs` (#4) | on "Run again" | `202 { run_id }` → subscribe to the stream below; `409 run_in_progress` → toast |
| GET `/api/runs/{run_id}/events` (#5, SSE) via `useSSE` | only while a run is in progress | `stock_done` → progress "23 of 40"; `cost` → running ₹; `done` → refetch forecasts, portfolio, runs/latest |

Caching: `useApi` keeps the last good response in memory keyed by URL, shows it at once on return to Home, and revalidates. No client cache for the SSE stream.
The feed call accepts a comma list for `trust`; if the API only accepts one value, call it with no `trust` filter and filter in the client.

## 5. Logic
1. Greeting: the frame's H1 is fixed text in both languages. Eyebrow is `as_of` formatted "Wed 9 Dec 2026" plus "after market close" when `market_open` is false, "market open" when true.
2. Ranking: the server sorts by `p_yes` descending. The client assigns rank = index + 1. Ties keep the server order (which breaks ties by ticker A to Z, see logic/forecast-and-calibration.md).
3. Collapsed view: show rows 1 to 5, then the "+N more in the middle" row where N = total − 8, then the last 3. With fewer than 9 forecasts, show all rows and no middle row.
4. Average: arithmetic mean of the 40 `p_yes`, one decimal.
5. Chance bar: fill width = `p_yes`%. One colour (indigo) for every row. Do not colour high numbers green or low numbers red: a rank is not a recommendation.
6. Day change: ▲ and `.up` when `change_pct` > 0, ▼ and `.down` when < 0, "0.0%" in muted text when 0.
7. Mood: `mood.key` and `mood.text` come from the server (rule in logic/explain-i18n-voice.md). The icon tile is ▲ on green for calm, a dot on grey for mixed, a warning triangle on amber for jumpy.
8. Fear meter: knob position = clamp((vix − 10) / (30 − 10), 0, 1) × 100%. Word: "Low" under 15, "Medium" 15 to 22, "High" above 22. For 12.84 the formula gives 14%; the frame draws 22% to keep the knob clear of the edge, so add a minimum of 8% and a maximum of 92% and do not chase the pixel.
9. Fakes card: show the 2 newest items with `trust` in {`rejected`, `injection`}, received today (IST). The right-hand note is "<short name> stays <p_yes>", from the forecast of `tickers[0]`, shown only when that forecast has no version newer than the item (so the fake changed nothing). Rules for the trust ladder and the scanner: logic/trust-and-injection.md.
10. Meters: fill = `current / limit` (drawdown uses absolute values, 0.0 of 8). State comes from `Limit.state` and is not recomputed in the client: `ok` green with a check and "OK", `near` amber with a triangle and "Close", `breach` red with a cross and "Over". The server marks `near` at 90% of a limit or more (see logic/portfolio-and-risk.md), which is why 9.2 of 10 and 27 of 30 both read "Close" on the frame.
11. Run again: POST, then switch the last-run card to its running state. When the `done` event arrives, refetch and show a toast.

Must not get wrong: every row shows the latest committed version of the forecast. Never show a number that is not in the ledger.

## 6. States
| State | What the UI shows |
|---|---|
| Loading | Header text at once. Mood card, table (9 row bars) and the three right cards as `Skeleton` blocks of the final sizes. |
| No run yet (`/api/forecasts` returns 0 rows or 404) | Table card becomes a `StateCard`: "No run yet today. Start one and the team will read 40 stocks. It takes about 7 minutes." with the button "Start today's run". Fakes and portfolio cards still render. |
| Run in progress | Last-run card: spinner dot, "Run #8 · 23 of 40 stocks", running ₹, "Run again" disabled. The table shows the previous run with a chip "from run #7". |
| Partial run (`run.status = "partial"`) | Rows without a new forecast show "not ready" in the chance cell and sort last. Chip "38 of 40 done". |
| No fakes today (`caught_today = 0`) | Card turns neutral (white): "No fakes caught today. 14 items checked." with the same link. |
| Market open | Eyebrow says "market open · prices delayed 15 min". Mood sentence in the present tense. |
| Stale market data (`stale = true`) | Amber note in the mood card: "Prices may be old. Last update 14:52 IST." |
| Error on forecasts | `StateCard` in the table area: "We could not load today's chances." with "Try again". Other cards are unaffected. |
| Error on portfolio or feed | That card alone shows a one-line error with "Try again". |
| After a shock | Changed rows show the new number with a small struck old number ("54", old "62") and the list re-sorts. Detail is on 12-shock-result-real. |
| API down | Full-page state from 20-states. |

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| H1 | none | Namaste. Here's what your team found today. | नमस्ते। आज आपकी टीम ने यह पाया। |
| Coral button | go to `/shock` | Something happened? Check it | कुछ हुआ है? जाँच लीजिए |
| Mood label and value | none | Market mood · Calm today | बाज़ार का मूड · आज शांत |
| Fear meter | none | Fear meter (VIX) · 12.84 · Low · Calm / Jumpy | डर का मीटर (VIX) · 12.84 · कम · शांत / बेचैन |
| Table title | none | Today's 40 chances, ranked | आज की 40 संभावनाएँ, क्रम से |
| Table subtitle | none | Chance each stock does better than the Nifty 50 by 6 Jan 2027 (4 weeks) | 6 जन 2027 तक (4 हफ़्ते) हर शेयर के Nifty 50 से बेहतर करने की संभावना |
| Column heads | none | # · Stock · Price today · Chance out of 100 · Honest range | # · शेयर · आज का भाव · 100 में से संभावना · ईमानदार दायरा |
| Row, "See why" | go to `/research/:ticker?tab=team` | See why | क्यों, देखिए |
| Middle row | expand or collapse | +32 more in the middle (ranks 6 to 37) · Show all 40 / Show fewer | बीच में 32 और (क्रम 6 से 37) · सभी 40 देखिए / कम देखिए |
| Average chip | none | Average 52.4 out of 100 | औसत 100 में 52.4 |
| Fakes title | none | We caught 2 fakes today | आज हमने 2 नकली ख़बरें पकड़ीं |
| Fakes link | go to `/news` | See how | कैसे, देखिए |
| Fake 1 | open item | "Reliance chairman arrested in ₹12,000 cr fraud" · WhatsApp forward. 140 copies in 9 minutes. Not used. · Reliance stays 58 | WhatsApp फ़ॉरवर्ड। 9 मिनट में 140 नकलें। इस्तेमाल नहीं हुआ। · Reliance 58 पर ही |
| Fake 2 | open item | TCS_analyst_note.pdf · Hidden text tried to give our AI orders. File not used. · TCS stays 47 | छिपे हुए शब्दों ने हमारे AI को हुक्म देने की कोशिश की। फ़ाइल इस्तेमाल नहीं हुई। · TCS 47 पर ही |
| Portfolio title | none | Practice portfolio · LIVE · day 1 | अभ्यास पोर्टफ़ोलियो · LIVE · पहला दिन |
| Meters | none | Biggest stock 9.2% · Reliance · max 10% · Close / Biggest sector 27% · Banking · max 30% · Close / Fall from peak 0.0% · stop at −8% · OK | सबसे बड़ा शेयर · सबसे बड़ा सेक्टर · ऊँचाई से गिरावट · सीमा के पास / ठीक |
| Portfolio link | go to `/portfolio` | Open | खोलिए |
| Last run | none | Run #7 done · 15:30 IST · 40 of 40 stocks · 412 AI calls · ₹186 · 6 min 40 s · Answers are checked on 6 Jan 2027. | रन #7 पूरा · 15:30 IST · 40 में से 40 शेयर · 412 AI कॉल · ₹186 · 6 मि 40 से · जवाब 6 जन 2027 को जाँचे जाएँगे। |
| Run again | POST `/api/runs` | Run again | फिर चलाइए |
| Toast, 409 | none | A run is already going. | एक रन पहले से चल रहा है। |
| Behind the scenes | go to `/behind` | Behind the scenes | पर्दे के पीछे |

## 8. Guardrails
- Under the table: "A chance, not a promise. A high number is not a tip. Education, not investment advice."
- Under the portfolio numbers: "Paper trades only. No real money. Not investment advice." The LIVE tag means "live paper book", and it always sits next to the words "day 1" or "paper".
- The shell footer carries the full disclosure, including "not a SEBI-registered adviser".
- The list is called "ranked", never "top picks", "best stocks" or "stocks to buy". The bottom three are shown with the same weight as the top five.
- No green or red on the chance numbers. Green and red are used only for today's price change, each with ▲ or ▼.
- No live accuracy or hit-rate figure anywhere on Home. Forecasts resolve from 6 Jan 2027.

## 9. Accessibility and projector
- Sizes: H1 26 px, card titles 19 px, portfolio value 30 px, chance numbers 24 px, row names 15 px, body 13 px or more. The 11 to 12 px text is limited to column heads, ticker lines and guardrail lines.
- The table is a real `<table>` in the build (the frame uses `role="table"` on divs). Each row is one link whose accessible name is "HDFC Bank, rank 1, chance 62 out of 100, range 55 to 68". Enter opens it.
- Chance bar has `role="img"` with `aria-label="62 out of 100"`. Fear meter has a text value ("12.84 · Low").
- Never colour alone: trust badges have an icon and words, meters have a word (OK, Close, Over), price moves have ▲ or ▼.
- Tab order: coral button, table rows, middle row, fakes link and items, portfolio link, Run again, Behind the scenes.
- Reduced motion: no bar grow-in, no skeleton shimmer.

## 10. Build notes
Web, create:
- `src/pages/Home.tsx` (replaces `src/pages/Desk.tsx` on route `/`)
- `src/components/home/{HomeHeader,MoodCard,FearMeter,RankedTable,RankedRow,ChanceBar,FakesCaughtCard,PortfolioMini,LastRunCard}.tsx`
- shared: `src/components/ui/{TrustBadge,Meter,GuardrailLine,Skeleton,StateCard,Toast}.tsx`, `src/hooks/{useApi,useMarket,useSSE}.ts`, `src/lib/format.ts` (`inr()` with `Intl.NumberFormat("en-IN")`, `pct()`)

API, create or extend:
- `routers/market.py` (GET `/api/market`), `routers/forecasts.py` (GET `/api/forecasts`), `routers/feed.py` (GET `/api/feed` with `caught_today`), `routers/portfolio.py` (GET `/api/portfolio`), `routers/runs.py` (latest, POST, SSE)
- `portfolio/limits.py` fills `Limit.state`; `data/universe.py` holds the 40 tickers with name and sector.

Order: forecasts table first (it is the core), then portfolio mini, then fakes card, then mood, then last run with Run again.
Shortcuts allowed: no sorting or filtering controls; the expand toggle can simply render all 40 rows in a scrolling card; "Run again" may be hidden behind `?admin=1` if a full run is too slow or costly for the stage.
Stub: if `/api/market` has no mood yet, show "Calm today" only when VIX < 15 and hide the sentence.

## 11. Done when
- [ ] `/` shows 8 rows plus the middle row after a completed run, and the ranks are 1 to 5 and 38 to 40.
- [ ] Every number in the table equals the same forecast in `/api/export/forecasts.csv` (latest version).
- [ ] The average chip equals the mean of the 40 values to one decimal.
- [ ] "Show all 40" lists 40 rows in descending order and "Show fewer" restores the collapsed view.
- [ ] Clicking HDFC Bank opens `/research/HDFCBANK?tab=team`.
- [ ] After loading the fake-fraud and trick-PDF samples, the coral card says "We caught 2 fakes today" with one "Fake or hype" and one "Trick hidden in document" badge, and both stock numbers are unchanged.
- [ ] With no fakes in the feed, the card shows the neutral "No fakes caught today" text.
- [ ] Portfolio value, change and the three meters match `/api/portfolio`, with ₹ in Indian grouping.
- [ ] "Something happened? Check it" opens `/shock`.
- [ ] "Run again" during a run shows the "already going" toast and does not start a second run.
- [ ] Stopping the API and reloading shows the error states, not a blank page.
- [ ] The Hindi toggle changes every label on the page. Tickers and numbers stay as they are.
- [ ] At 1440×900 nothing scrolls in the collapsed view.

## 12. Demo line
"This is the whole universe, all 40 stocks, ranked by the chance of beating the Nifty in four weeks, bottom of the list included. Next to it are the two fakes we refused to use today, and the paper portfolio with its three limits."
