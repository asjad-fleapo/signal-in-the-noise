# 15-portfolio: Practice portfolio
Frame: screens/15-portfolio.html · Route: `/portfolio` · Size: 1440×900

## 1. Purpose
- User need: "If I had followed these chances with practice money, how would it be going, and how do you stop one bad call from hurting me?" The screen answers with one live number, three safety limits, the holdings, and an honest look at how the same rules did on past years.
- Requirement served: 6 (risk: paper portfolio, position, sector and drawdown limits). Also 8 (guardrails: paper only, no promised returns) and 3 (each holding shows its chance out of 100).
- Scoring it moves: portfolio Sharpe and drawdown (15%). Judges see the limits being enforced and how close the book is to each one. It also protects the honesty of the calibration and portfolio criteria: LIVE (day 1, no Sharpe yet) and BACKTEST (14.2% a year, Sharpe 1.18) are in two visibly different panels, so nobody can read a backtest as a live result.

## 2. Entry and exit
Arrive from:
- Sidebar "Practice portfolio" (any frame), and the sidebar "Practice money" card.
- 02-home, the practice portfolio summary card.
- 04-research-verdict, after "Add to practice portfolio (paper)" succeeds (toast link "See it in the portfolio").
- 12-shock-result-real, "See the portfolio" next to the 6% → 3% change.
- 16-what-if, sub-nav "Overview".

Leave to:
- Sub-nav "What if…?": `/portfolio/what-if` (16-what-if).
- A holdings row: `/research/:ticker` (03-research-team).
- "Show all 15": expands the table in place (the two cards in row C become one scrolling list). No route change.
- BACKTEST tag or caveat link: `/report-card` (07-report-card), which holds the full backtest method.

## 3. Layout and components
Page file: `apps/web/src/pages/Portfolio.tsx`. Usable area 1160×768. Heights: header 56, gap 14, row A 214, gap 14, row B 118, gap 14, row C 338. Total 768.

1. Header (56). Eyebrow "Practice money · paper only", `h1` "Practice portfolio", the amber note pill "Paper money, not real. Nothing here moves real rupees." Right: `PortfolioTabs` (`src/components/portfolio/PortfolioTabs.tsx`, props `active: "overview" | "what-if"`), a `.seg` with two `NavLink`s.
2. Row A, two panels (452px and the rest).
   - `LiveBookCard` (`src/components/portfolio/LiveBookCard.tsx`, props `portfolio: Portfolio`). White `.card` with the green `.lv` "● LIVE" tag. Value at 42px, change with a triangle icon and sign, start line, then three rows: NIFTY 50 since we started, Smoothness (Sharpe), Cash.
   - `BacktestCard` (`src/components/portfolio/BacktestCard.tsx`, props `backtest: Backtest`, `lang: Lang`). Dashed 2px border, tinted fill (class `.btpanel` in the frame), `BacktestTag` (`src/components/ui/BacktestTag.tsx`). Four `StatTile`s (label, 30px number, comparison line) and the caveat line with a warning triangle.
3. Row B, `LimitMeters` (`src/components/portfolio/LimitMeters.tsx`, props `limits: Limit[]`). One card, a title cell plus three `Meter`s (`src/components/ui/Meter.tsx`, props `label`, `current`, `limit`, `detail`, `state: "ok" | "near" | "breach"`, `format?: (n) => string`). Each meter: label, state pill (icon + word), 28px number, "of 10% limit · Reliance", the track with a fill and the black `.lim` mark.
4. Row C (the rest and 486px).
   - `HoldingsTable` (`src/components/portfolio/HoldingsTable.tsx`, props `holdings: Holding[]`, `cashPct: number`, `dayChange: Record<string, number>`, `maxRows = 9`, `onRowClick(ticker)`). Columns: Stock, Sector, Share of portfolio (bar + number), Chance / 100, Today. Rows after the ninth collapse into "6 smaller holdings". Cash is always the last row.
   - `DrawdownChart` (`src/components/portfolio/DrawdownChart.tsx`, props `points: { date: string; pct: number }[]`, `stopPct = -8`, `maxDrawdownPct`). Inline SVG, dashed panel, `BacktestTag`, stop line with label, lowest point with label, then one sentence and the `GuardrailLine` (`src/components/ui/GuardrailLine.tsx`).

Shell: `AppShell`, `Sidebar`, `TopBar`, `GuardrailFooter` from `src/components/shell/`.

## 4. Data
All shapes are in api-contract.md.

| Call | When | Used for |
|---|---|---|
| `GET /api/portfolio` (§16) → `Portfolio` | on load, refetch on window focus, every 60 s while `market_open` | LIVE card, meters, holdings |
| `GET /api/portfolio/backtest` (§17) → `Backtest` | on load, cache for the session (static JSON) | BACKTEST card, drawdown chart |
| `GET /api/forecasts` (§6) → `Forecast[]` | on load (shared cache with Home) | "Today" column: `change_pct` by ticker |
| `GET /api/market` (§2) | already polled by the shell | `market_open`, `stale` |

Field to UI mapping:
- `Portfolio.value` → "₹10,01,240" (`Intl.NumberFormat("en-IN")`). `change_pct` → "+0.12%". `value − start_value` → "up ₹1,240". `day` and `started_on` → "Day 1 · started Wed 9 Dec 2026". `start_value` → "Started with ₹10,00,000".
- `nifty_change_pct` → "+0.42%", and `change_pct − nifty_change_pct` → "we are 0.30 pts behind" (or "ahead").
- `sharpe === null` → "Needs 20 trading days", mini bar at `(20 − sharpe_ready_in_days) / 20`, text "1 of 20". When not null, show the number with 2 decimals.
- `cash_pct` → "18%", `value × cash_pct / 100` → "₹1,80,223".
- `limits[]` (keys `position`, `sector`, `drawdown`) → the three meters: `current`, `limit`, `detail` ("Reliance", "Banking", "day 1"), `state`.
- `holdings[]` sorted by `weight_pct` descending → rows. `p_yes` → Chance. `sector` → Sector.
- `Backtest.cagr_pct`, `nifty_cagr_pct`, `sharpe`, `nifty_sharpe`, `max_drawdown_pct`, `worst_month_pct`, `from`, `to`, `caveat[lang]` → BACKTEST card. `Backtest.drawdown[]` → chart.

## 5. Logic
Shared rules: logic/portfolio-and-risk.md (sizing §1, limits §2, fills §4, metrics §5). The page computes nothing about risk itself. It only formats.

1. Meter state comes from the API (`Limit.state`). Thresholds, for reference: position near at ≥ 9%, breach above 10%. Sector near at ≥ 27%, breach above 30%. Drawdown near at ≤ −6%, breach at ≤ −8%.
2. Meter geometry: the track shows 0 to 120% of the limit, so the black mark sits at 83.3% of the width and there is room to draw a breach. Fill width = `min(|current| / (|limit| × 1.2), 1) × 100%`. A value of 0 draws a 4px stub so the bar is not empty.
3. State pill: `ok` → tick + "OK" (green). `near` → "!" + "Close to limit" (amber). `breach` → cross + "Over the limit" (red). The fill colour follows the state. The word is always present.
4. Holdings bar width = `weight_pct × 4px` (10% = 40px). The largest holding gets the word "largest" and an amber bar when the position limit is `near`.
5. Collapse rule: show the top 9 holdings by weight, then one row "N smaller holdings" with the summed weight, the range of their chances ("52 to 57"), and their weighted day change. If there are 9 or fewer, no collapse row.
6. Day change column: `Forecast.change_pct` for the ticker. Triangle up or down plus a sign. Cash shows "0.0%".
7. Drawdown chart: x = date (linear), y = `pct` from 0 at the top to −8.9 at the bottom (18px per point in the frame). The stop line is at −8. The labelled low is the minimum of `drawdown[]` and must equal `max_drawdown_pct`. The sentence under the chart is `"The rules stayed {8 − |max_drawdown_pct|} pts inside the stop line."` when the backtest never crossed, otherwise `"The stop was hit {n} times in the backtest."`
8. Never mix the two modes. Nothing from `Backtest` may be rendered inside `LiveBookCard`, and the reverse. Every backtest number sits inside a dashed panel with the BACKTEST tag.
9. Sharpe is never estimated from fewer than 20 daily returns. If `sharpe` is null the UI must not show a number, a dash that looks like zero, or the backtest Sharpe in its place.
10. Design-data note: the frame shows day 1 at +0.12% against NIFTY +0.42%. The app shows whatever the API computes. If the first book fills at the 9 Dec close, both may read 0.00% on day 1, and that is fine.

## 6. States
- Loading: skeletons (`Skeleton`) with the same block sizes. The LIVE and BACKTEST tags render at once so the two panels are told apart even while loading.
- No book yet (`holdings` empty, before the first run commits): LIVE card shows "₹10,00,000 · waiting for the first run", meters at 0 with "OK", holdings card shows a `StateCard` "No paper trades yet. The first book is built when run #7 finishes." Backtest panel still shows.
- Error on `/api/portfolio`: `StateCard` in place of row A left, row B and holdings: "We could not load the practice book. Try again." with a retry button. The backtest panel is independent and still renders.
- Error on `/api/portfolio/backtest`: dashed panels show "Backtest results are not available right now." The live side is unaffected.
- Stale prices (`MarketStrip.stale`): a small "prices from 15:10, may be old" note under the value. Numbers stay.
- Market closed: no change in layout. "Today" keeps the last session's change.
- Limit `near`: amber pill and bar, as drawn. Limit `breach`: red pill "Over the limit" and a line under the meters: "The rule trims this at the next rebalance. No new adds until then."
- Drawdown stop active: a red banner above row B: "The −8% stop is on. The rule cut every position by half. New adds are paused." (logic/portfolio-and-risk.md §6).
- Queued trades (`trades` with a future fill): a line under the holdings title: "1 change waiting: HDFC Bank 6% → 3%, fills at the close on 10 Dec."
- Sharpe ready (day 20 or later): the row shows "Smoothness (Sharpe) 0.92" and the mini bar disappears.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Sub-nav, tab 1 | stays on `/portfolio` | Overview | सारांश |
| Sub-nav, tab 2 | go to `/portfolio/what-if` | What if…? | अगर ऐसा हो तो…? |
| Holdings row | go to `/research/:ticker` | (row) | (row) |
| Collapse row | expand to all holdings | Show all 15 | सभी 15 दिखाइए |
| BACKTEST tag | go to `/report-card` | BACKTEST | BACKTEST |
| Retry | refetch | Try again | फिर कोशिश कीजिए |

Key strings:
- Title: "Practice portfolio" / "अभ्यास पोर्टफ़ोलियो". Note: "Paper money, not real. Nothing here moves real rupees." / "यह काग़ज़ी पैसा है, असली नहीं। यहाँ असली रुपये नहीं लगते।"
- LIVE card: "Live practice book" / "लाइव अभ्यास खाता". "Started with ₹10,00,000 of practice money." / "₹10,00,000 के अभ्यास के पैसे से शुरू।" "Needs 20 trading days" / "20 कारोबारी दिन चाहिए". "Cash, not invested" / "नकद, लगाया नहीं गया".
- BACKTEST card: "Same rules, tried on past years" / "वही नियम, पिछले सालों पर आज़माए गए". Tiles: "Growth a year" / "सालाना बढ़त", "Smoothness" / "स्थिरता", "Biggest dip" / "सबसे बड़ी गिरावट", "Worst month" / "सबसे ख़राब महीना". Caveat: `Backtest.caveat[lang]`.
- Limits: "Safety limits" / "सुरक्षा सीमाएँ". "Largest single stock" / "सबसे बड़ा एक शेयर". "Biggest sector" / "सबसे बड़ा सेक्टर". "Dip from the highest point" / "सबसे ऊँचे स्तर से गिरावट". States: "OK" / "ठीक", "Close to limit" / "सीमा के पास", "Over the limit" / "सीमा से ऊपर".
- Holdings: "What the practice book holds" / "अभ्यास खाते में क्या है". Columns: Stock / शेयर, Sector / सेक्टर, Share of portfolio / पोर्टफ़ोलियो में हिस्सा, Chance / 100 / संभावना / 100, Today / आज.
- Chart: "Dips from the highest point" / "सबसे ऊँचे स्तर से गिरावट", "Stop line −8%" / "रोक रेखा −8%", "Lowest: −7.2%" / "सबसे नीचे: −7.2%".

## 8. Guardrails
- Shown: the header note, the `GuardrailLine` in the chart panel ("Practice money only. Paper trades, no real money moves. Backtest numbers are not live results and promise nothing about the future."), the BACKTEST caveat, and the shell footer.
- Never say: "returns you will get", "profit", "invest ₹X", "buy", "sell", "outperformed, so…". The backtest is described as "same rules, tried on past years", never as a track record.
- No real-money controls: no deposit, no broker link, no order ticket.
- The live card must not show an annualised return or a Sharpe figure before day 20.

## 9. Accessibility and projector
- Sizes: value 42px, tile and meter numbers 28 to 30px, labels 14 to 15px, table text 13px, chart labels 12px in SVG.
- Never colour alone: LIVE and BACKTEST have text tags and different borders (solid vs dashed). Meter states have an icon and a word. Day change has a triangle and a sign. The stop line is dashed and labelled.
- Meters: `role="img"` with `aria-label` such as "9.2 percent used of a 10 percent limit, close to limit". Chart: `role="img"` with a sentence that names the low and the stop.
- Holdings is a real `<table>` with `<th scope="col">`. Rows are focusable links, Enter opens research.
- Sub-nav buttons use `aria-pressed` (or `aria-current="page"` on links). Focus ring from tokens.
- Contrast: amber and red text use the `-deep` tokens on `-soft` fills (≥ 4.5:1). No animation is needed. If the fill animates on load, respect `prefers-reduced-motion`.

## 10. Build notes
Web, create: `pages/Portfolio.tsx`, `components/portfolio/{PortfolioTabs,LiveBookCard,BacktestCard,LimitMeters,HoldingsTable,DrawdownChart}.tsx`, `components/ui/{Meter,BacktestTag,GuardrailLine,StateCard,Skeleton}.tsx` (shared, may already exist from 00-components). Add the route in `src/main.tsx`. Add strings to `i18n/{en,hi}.ts` under `portfolio.*`.

API, create: `routers/portfolio.py` (`GET /api/portfolio`, `GET /api/portfolio/backtest`), `portfolio/{book,limits,metrics}.py`, `store/backtest.json` from `scripts/backtest.py`.

Build order: 1) `Meter` and `LimitMeters` with fixture data, 2) `LiveBookCard`, 3) `HoldingsTable`, 4) `BacktestCard` and `DrawdownChart` from the static JSON, 5) wire the API, 6) states.

Shortcuts allowed: the drawdown chart can be a plain SVG polyline with no axis library. `Backtest` can ship as a committed JSON file. The "Today" column can be dropped if `/api/forecasts` is slow, but the Chance column must stay. Expand-all can simply let the card scroll.

Stub until ready: `trades` queue line, the drawdown-stop banner (keep the code path, it will not trigger in the first days).

## 11. Done when
- [ ] `/portfolio` loads with the sidebar item "Practice portfolio" active and the "Overview" tab pressed.
- [ ] The LIVE panel shows the value from `GET /api/portfolio` with Indian grouping, the day count and the start amount.
- [ ] With `sharpe: null` the page says "Needs 20 trading days" and shows "N of 20". No Sharpe number appears anywhere in the LIVE panel.
- [ ] The BACKTEST panel has a dashed border, the BACKTEST tag, four numbers from `GET /api/portfolio/backtest`, and the caveat sentence.
- [ ] Three meters show current, limit, the black limit mark, and a word state. Setting a holding to 9.2% in the database shows "Close to limit". Setting it to 5% shows "OK".
- [ ] Holdings weights plus cash add up to 100% (within 0.1).
- [ ] Clicking a holdings row opens that stock's research page. "What if…?" opens `/portfolio/what-if`.
- [ ] The chart shows the −8% stop line and labels the lowest point, and that label equals the "Biggest dip" tile.
- [ ] Stopping the API shows the error card with "Try again", and the page does not crash.
- [ ] Switching to हिं changes every label on the page. Numbers stay in Latin digits.
- [ ] At 1440×900 nothing scrolls or overflows.
- [ ] No text on the page contains "buy", "sell" or a promised return.

## 12. Demo line
"This is practice money, and it is day one, so we show no Sharpe yet. On the right, in the dashed box, is how the same rules did on past years, clearly marked as a backtest. The three meters are hard limits: no stock above 10%, no sector above 30%, and a stop at minus 8%."
