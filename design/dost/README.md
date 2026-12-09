# Dost: end-to-end design set (Direction C)

The full screen set for "Signal in the Noise" in the approved Dost direction, as separate frames, each paired with an implementation spec. A coding agent should be able to build `apps/web` and `apps/api` from this folder alone.

## How to view

```bash
cd design/dost && python3 -m http.server 8791 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8791/canvas.html`.

- The canvas is a Figma-style board: every frame is a live artboard, grouped by flow, with arrows for the transitions.
- Pan: drag, or scroll. Zoom: ⌘/Ctrl + scroll, the − / + buttons, `0` = fit all, `1` = 100% on the selected frame. Double-click a frame to fit it.
- Click a frame (or a row in the left list) to open the side panel: summary, "Open frame ↗" (the screen at 1:1 in a new tab), "Open spec ↗", and the spec rendered inline.
- `canvas.html` also opens straight from disk (`file://`). The inline spec view needs the local server; from disk you get the links only.
- Frames need a network connection once, for the Tailwind browser build and Google Fonts.

## What is in here

| Path | What it is |
|---|---|
| `canvas.html` + `frames.js` | The board and its manifest (id, title, group, file, spec, size, position, summary, `flowsTo`). |
| `tokens.css` | Tailwind 4 `@theme` tokens plus the component classes. Paste into `apps/web/src/index.css` under the tailwindcss import. |
| `_frame-template.html` | The boilerplate each frame copies: head, icon sprite, sidebar, top bar, guardrail footer, helper script. The blocks between `@shell` markers are identical in every screen. |
| `screens/NN-slug.html` | One screen in one state per file. Desktop 1440×900 (00 is 1440×1800). Mobile 390×844. |
| `specs/NN-slug.md` | One spec per frame, 12 headings: Purpose, Entry and exit, Layout and components, Data, Logic, States, Interactions and copy, Guardrails, Accessibility and projector, Build notes, Done when, Demo line. |
| `api-contract.md` | Every endpoint, the TypeScript types, the Pydantic sketch, SSE event shapes, SQLite tables. |
| `logic/*.md` | Shared logic the specs link to: pipeline, citations, trust-and-injection, forecast-and-calibration, portfolio-and-risk, explain-i18n-voice, market-shock, guardrails. |
| `flows.md` | User flows and screen transitions (Mermaid), including the three Market Shock sequences. |
| `PLAN.md` | The plan this set was built from. |

## Frames

| Id | Screen | Route | Group |
|---|---|---|---|
| 00-components | Component sheet | (dev only) | Foundation |
| 01-onboarding | First run, guardrail acknowledgement | `/welcome` | Foundation |
| 02-home | Home: 40 chances ranked, fakes caught, portfolio summary | `/` | Core research |
| 03-research-team | Research: findings + team chat | `/research/:ticker?tab=team` | Core research |
| 04-research-verdict | Research: Judge's verdict, 62 out of 100 | `/research/:ticker?tab=verdict` | Core research |
| 05-receipt-sheet | Receipt drawer open on S1 | `…&receipt=S1` | Core research |
| 06-source-viewer | Full document with highlighted passages | `/sources/:sourceId` | Core research |
| 07-report-card | Append-only forecast ledger, backtest calibration, exports | `/report-card` | Core research |
| 08-news-check | "Is this news real?" feed with trust badges | `/news` | Trust & Market Shock |
| 09-add-item | Add-item modal | `/news?add=1` | Trust & Market Shock |
| 10-shock-idle | Market Shock, ready | `/shock` | Trust & Market Shock |
| 11-shock-checking | Market Shock, live pipeline | `/shock/:shockId` | Trust & Market Shock |
| 12-shock-result-real | Real rate hike: chances changed | `/shock/:shockId` | Trust & Market Shock |
| 13-shock-result-fake | Fake claim stopped at "Is it real?" | `/shock/:shockId` | Trust & Market Shock |
| 14-shock-result-injection | Trick PDF stopped at Scan | `/shock/:shockId` | Trust & Market Shock |
| 15-portfolio | Practice portfolio: live vs backtest, limits | `/portfolio` | Risk |
| 16-what-if | Stress tests and the de-risk plan | `/portfolio/what-if` | Risk |
| 17-explain-en | Plain-language card, English | `/explain/:ticker` | Explain |
| 18-explain-hi | Same in Hindi, voice playing | `/explain/:ticker` (हिं) | Explain |
| 19-behind-scenes | Run log, agent timeline, cost | `/behind` | Engineering |
| 20-states | Empty / loading / error / stale / closed / API down | (reference) | Engineering |
| 21-m-home, 22-m-research, 23-m-explain | Mobile concepts, later pass | same routes | Mobile |

## Rules that hold on every screen

1. **No invented track record.** Calibration, Sharpe, CAGR and drawdown appear only with the BACKTEST tag until live forecasts resolve on 6 Jan 2027. The live book shows "Sharpe needs 20 trading days".
2. **Every factual claim has a receipt** (an exact passage), and a support status from the verifier: supported, reworded, opinion or cut. A factual claim with no passage is cut before it is published.
3. **Nothing changes until it is confirmed.** Feed items pass the rule-based injection scanner before any LLM reads them, then the trust ladder. Unverified, rejected and quarantined items never reach the agents.
4. **The ledger is append-only.** A revision adds a version with a time and a reason. Old versions are shown crossed out, never edited or deleted.
5. **Education, not advice.** The guardrail footer is always visible, a guardrail line sits next to every forecast and portfolio number, all trades are paper trades, and the UI never uses "buy", "sell" or promised returns.
6. **Chances are integers out of 100**, and the opposite chance is always stated ("62 in 100 it does better, 38 in 100 it doesn't").

## Build order for the coding agent (deadline: Devfolio, Thu 10 Dec 2026, 22:00 IST)

Scoring drives the order: calibration 20%, citation faithfulness 20%, manipulation resistance 20% (tie-breaker), portfolio 15%, UX 15%, engineering 10%. "Results win, not demos", and the judges re-run a feed item live. So the backend pipeline, the ledger and the shock path come before visual polish. Hours are working hours, roughly 20 available, with the last 3 kept as buffer.

| # | Hours | Build | Read | Unlocks |
|---|---|---|---|---|
| 0 | 1 | Foundation: paste `tokens.css`, fonts, `types.ts`, `lib/format.ts`, i18n skeleton, `AppShell` + sidebar + top bar + footer, routes, `store/db.py` with tables and the append-only trigger, `models.py`, `/api/market`. | `specs/00-components.md`, `api-contract.md` | every screen |
| 1 | 4 | Pipeline for the 40 stocks: data fetchers with fixtures fallback, source store + chunker, Research → Bull ∥ Bear → Skeptic → Verifier → Judge, shrinkage, ledger v1, cost accounting, `llm_cache`. Start the full run in the background as soon as it works: it takes minutes and costs about ₹186. | `logic/pipeline.md`, `logic/citations.md`, `logic/forecast-and-calibration.md` | calibration 20%, citations 20% |
| 2 | 2.5 | Screens 02, 03, 04, 05 + `/api/forecasts`, `/api/research/{ticker}`, `/api/sources/{id}`. Receipt drawer with the highlighted passage. | specs 02–05 | UX 15%, citations visible |
| 3 | 4 | Market Shock: injection scanner (rules first, 0 LLM calls), trust ladder, affected-stock selection, partial re-run, diff, ledger v2, portfolio re-check, SSE. Screens 10–14, then 08 and 09. Bundle the three presets and rehearse each until it finishes in under 60 s. | `logic/market-shock.md`, `logic/trust-and-injection.md`, specs 08–14 | manipulation 20% + tie-breaker, the live judging moment |
| 4 | 2 | Report card 07 + exports (`forecasts.csv`, `portfolio.csv`, README block). Run `scripts/backtest.py` once and commit `store/backtest.json` (or ship the reduced version described in the logic doc, clearly labelled). | spec 07, `logic/forecast-and-calibration.md` | calibration evidence, submission outputs |
| 5 | 2 | Practice portfolio: sizing, limits, paper fills, screen 15, the "Add to practice portfolio" action on 04, stress presets and screen 16. | `logic/portfolio-and-risk.md`, specs 15–16 | portfolio 15% |
| 6 | 1.5 | Explain 17 + 18: explainer agent, Hindi with the back-translation check, Web Speech voice. | `logic/explain-i18n-voice.md`, specs 17–18 | UX 15% (bonus: voice) |
| 7 | 1 | Behind the scenes 19, states from spec 20 on the main screens, onboarding 01, banned-phrase filter. | specs 19, 20, 01, `logic/guardrails.md` | engineering 10%, guardrails |
| 8 | 2 | Deploy on Render (persistent disk for SQLite, or commit the ledger export), paste the README outputs block into the repo README, declare model and data sources, final full run, rehearse the three shocks on the deployed URL at 1440×900. | README block from 07 | submission |

If time runs short, cut in this order (each cut keeps the scoring criteria intact): mobile frames 21–23 (already "later pass") → custom scenario on 16 → source viewer 06 (the drawer on 05 already shows the passage; link "Open original" instead) → onboarding 01 as a simple one-line banner → agent timeline chart on 19 (keep the numbers) → Hindi for screens other than Explain and the shell. Never cut: the ledger, the verifier, the scanner-before-LLM order, the three shock outcomes, the guardrail copy, or the BACKTEST labels.

Verification is by running the app and by automated tests: each spec ends with a "Done when" checklist, and tests are required (pytest for the API, Vitest for the web). Each phase adds tests for its own logic.

## Decisions made while building this set

- Claim support counts follow PLAN.md: 14 claims = 11 checked + 1 reworded + 1 opinion + 1 cut. (BRIEF.md revision 2 says "12 supported", which sums to 15.)
- Routes were renamed from the scaffold (`/company`, `/feed`) to match the Dost nav: `/research/:ticker`, `/news`, `/report-card`, `/explain/:ticker`, `/behind`.
- New API routes live under `/api`; the scaffold's `/health` and `/prices/{ticker}` are unchanged. Probabilities travel as integers 0–100.
- Frames 02–06, 08–11 and 15–18 show the state before the RBI shock (HDFC Bank 62). Frames 07 and 12 show the state after it (54, ledger v2).

## Open items (decide before or while building)

1. **How will judges inject the "real" event?** If their rate hike is simulated, the strict trust ladder cannot find it on rbi.org.in and will hold it as "Not confirmed yet". `logic/market-shock.md` describes the preset and mirror-host options (`OFFICIAL_MIRROR_HOSTS`, `SHOCK_REPLAY`). Ask the organisers, then pick one.
2. **Benchmark.** The question says "beat the NIFTY 50". yfinance `^NSEI` is the price index, not total return. The docs use `^NSEI` and say so in the README block.
3. **Backtest and cost figures are design placeholders** (Brier 0.236, Sharpe 1.18, ₹186 per run) until `scripts/backtest.py` and a real run produce them. Replace every one with the measured value, or show "not run yet". Never ship the placeholder as a result.
4. **Shrinkage slope.** Fitting the brief's buckets gives about 0.62 above 60 (not 0.75), so the Judge's raw 69 becomes the published 62. `logic/forecast-and-calibration.md` uses the fit.
5. **Sizing vs sample holdings.** The rule (0 below 52, 62 → 6%, 54 → 3%) cannot produce the brief's TCS 5% at 47 or ITC 4.2% at 44. The frames keep the brief's holdings as illustration; the real book will follow the rule.
6. **De-risk plan.** Frame 16 trims the most market-sensitive holdings first (cash 18% → 30%, result −6.9%). `logic/portfolio-and-risk.md` scales all holdings (31.7%, −7.0%). Pick one; the frame's version is the easier one to explain.
7. **Shock column widths.** Frames 10–11 use 360 / 380 / rest; result frames 12–14 use 280 / 324 / rest so the outcome gets more room. Spec 12 animates the change. Use one width if the animation is not worth the time.
8. **Hindi scope.** Agent text (claims, turns, reasons, the "why") is English only in the contract. Hindi covers the shell, labels and the Explain card.
9. **Invented sample values** in frames (some prices, bands for stocks other than HDFC Bank, per-step timings, filing text around the cited passages) are illustration only. The app shows live values.
10. **Unconfirmed externals.** NSE and BSE announcement endpoints may block bots, so fixtures are the fallback. LLM SDK specifics (model ids, prompt caching, structured output) are marked "confirm in the SDK docs" in `logic/pipeline.md`.
