# Dost (Direction C): end-to-end screen set, build plan

Goal: a Figma-like set of SEPARATE screen frames for Direction C ("Dost"), each paired with an implementation spec, so a coding agent building `apps/web` (React 19 + react-router 7 + Tailwind 4 + TypeScript) and `apps/api` (FastAPI, Python) has full context for every screen: why it exists, what it shows, where the data comes from, the logic, the flows, the states, and how to know it's done.

Sources of truth (read these first):
- `design/BRIEF.md`: product, the 8 requirements, canonical sample data, and REVISION 2 (which overrides earlier numbers: backtest-only track record, live vs backtest portfolio, 40-stock ledger, claim support statuses, cost figures).
- `design/c-conversational.html`: the approved visual direction (palette, fonts, agent characters, receipt chips, dot grid, trust badges, tone). It's large (~1,950 lines); grep it for what you need.
- Handbook scoring: Brier calibration 20%, citation faithfulness 20%, manipulation resistance 20% (tie-breaker), portfolio Sharpe/drawdown 15%, explainability & UX 15%, engineering (design, cost) 10%. "Results win, not demos." Live Market Shock at judging: real rate hike / fake fraud claim / poisoned document; judges add a feed item and re-run live.
- Data: LIVE public data on real NSE tickers (yfinance prices, news RSS, exchange filings, RBI releases). There is no provided dataset.
- Existing code: `apps/api/{main.py,llm.py,agents/,citations/,guardrails/,portfolio/,data/{prices,news,filings}.py}`; `apps/web/src/{main.tsx,api.ts,components/Layout.tsx,pages/Desk.tsx}`. The scaffold is thin; specs should name the files to create.

## Output layout (everything under design/dost/)
```
design/dost/
  README.md            index: how to view, frame list, build order for the coding agent
  canvas.html          Figma-like board: all frames as artboards on a pannable/zoomable canvas, grouped by flow, arrows between frames, click a frame → side panel (title, summary, links to frame + spec)
  frames.js            window.FRAMES manifest (id, title, group, file, spec, w, h, x, y, summary, flowsTo[]), loaded by canvas.html via <script> (must work from file://)
  tokens.css           Tailwind 4 @theme block (colors, fonts, radii, shadows, spacing), ready to paste into apps/web/src/index.css
  _frame-template.html  the boilerplate every frame copies
  screens/NN-slug.html  ONE screen in ONE state per file, fixed artboard size
  specs/NN-slug.md      one spec per frame (frames that are states of one screen may share a spec; say so)
  logic/*.md           cross-cutting logic (below)
  api-contract.md      every endpoint + TypeScript types + Pydantic model sketches + SSE event shapes
  flows.md             user flows and screen-to-screen transitions (Mermaid), including the 3 Market Shock sequences
```

## Frame rules
- Desktop frames are 1440×900 (the build target: judging is on a projector). Mobile frames are 390×844, few in number, and labelled "later pass".
- Each frame is standalone HTML: Tailwind 4 browser build `<script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4"></script>` with the SAME @theme block as tokens.css, inlined in `<style type="text/tailwindcss">`, plus Google Fonts. `html,body{width:1440px;height:900px;overflow:hidden}`. No other libraries, no web images, inline SVG only.
- Use realistic data from BRIEF.md (REVISION 2 wins). ₹ with Indian digit grouping. The guardrail line appears on every screen that shows a forecast or the portfolio.
- The app shell is shared on every desktop frame: left sidebar nav (Home, Research, Report card, News check, Market Shock, Practice portfolio, Explain, Behind the scenes), a top bar (market strip, language toggle EN/हिं, Listen), and a persistent guardrail footer. Draw it identically on every frame.

## Frame list (ids are fixed; agents may add states but not rename)
Group "Foundation"
- 00-components: component sheet (buttons, receipt chip, trust badges ×4, claim support badges ×4, 10×10 dot grid, agent avatars ×4 + chat bubble, chance card, meters, sidebar, top bar, guardrail footer, toast, bottom sheet, empty/loading skeletons). Size 1440×1800 allowed.
- 01-onboarding: first-run: what this is, "we teach, we don't tip", paper-only, not SEBI-registered, language pick, "I understand" (guardrails).
Group "Core research"
- 02-home: Desk: market mood, "Today's 40 chances, ranked" (top 5 + bottom 3 + "+32 more"), "We caught 2 fakes today", practice portfolio summary, last run info.
- 03-research-team: HDFC Bank: "What our research found" (claims with support badges + receipt chips), team chat debate (Bull/Bear/Skeptic), run status.
- 04-research-verdict: HDFC Bank: Judge verdict card, 62/100 dot grid + band + backtest calibration line, "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut", "Add to practice portfolio (paper)" with suggested size.
- 05-receipt-sheet: same screen with the receipt bottom sheet/side drawer open on [S1], showing the exact passage highlighted.
- 06-source-viewer: full document view: metadata, highlighted passages, "used in 3 answers" back-links, support summary.
- 07-report-card: Forecast ledger: summary strip, append-only rule, 8 of 40 rows with v1 struck → v2, backtest calibration chart + caveat, downloads (forecasts.csv, portfolio.csv, Copy README block).
Group "Trust & Market Shock" (the live judging moment)
- 08-news-check: "Is this news real?" feed with 4 trust badges and plain reasons; filter; "Paste something to check".
- 09-add-item: add-item modal: paste text / link / upload PDF, source field, "Check & re-think".
- 10-shock-idle: Market Shock projector view: 3 scenario quick-picks + composer, current chances for affected stocks.
- 11-shock-checking: live pipeline mid-run (Got it → Scan → Is it real? → Re-research → Team re-thinks → Judge → Risk check) with sub-checks ticking, streaming team messages.
- 12-shock-result-real: rate hike: "Here's what changed": HDFC 62 → 54 with before/after dot grids, plain why + receipts incl. new [S7], other stocks, position 6% → 3%, banking 27% → 21%, ledger v2 written, cost "23 calls · ₹9.40 · 38 s".
- 13-shock-result-fake: fake fraud claim stopped at "Is it real?": reasons (no exchange filing, no trusted outlet, 140 identical posts in 9 min), chance unchanged 58, "3 calls · ₹0.60", copy-a-polite-reply.
- 14-shock-result-injection: trick PDF stopped at Scan: hidden text shown, file quarantined, chance unchanged 47, "0 LLM calls · ₹0".
Group "Risk"
- 15-portfolio: practice portfolio: LIVE (₹10,01,240, day 1, Sharpe needs 20 days) vs BACKTEST (CAGR 14.2% vs 11.6%, Sharpe 1.18 vs 0.84, max dip −7.2%); 3 limit meters; holdings; drawdown chart.
- 16-what-if: stress tests: Repo +50 bps, Nifty −10% (breaches −8% stop → de-risk plan), IT −15%, INR −5%; custom scenario.
Group "Explain"
- 17-explain-en: plain-language card for HDFC Bank, dot grid, jargon chips, Listen.
- 18-explain-hi: same in Hindi, with the voice player in its "playing" state.
Group "Engineering"
- 19-behind-scenes: run log, agent timeline, calls/tokens/₹/time/cache, model + data sources declared, last runs.
- 20-states: empty / loading / error / stale-data / market-closed / API-down states for the main screens.
Group "Mobile (later pass)"
- 21-m-home, 22-m-research, 23-m-explain (390×844).

## Spec template (specs/NN-slug.md): use these headings in this order
1. **Purpose**: the user need, which of the 8 requirements it serves, and which scoring criteria it moves (and how).
2. **Entry and exit**: how users arrive and where each action leads (frame ids).
3. **Layout and components**: regions top-to-bottom; each component with its React name, file path (apps/web/src/...), and props.
4. **Data**: the endpoints it calls (link to api-contract.md), when (on load / poll / SSE), caching, and which fields map to which UI.
5. **Logic**: step by step, with formulas and thresholds (link to logic/*.md for shared logic). Spell out anything the coding agent must not get wrong.
6. **States**: loading, empty, error, partial, stale, and edge cases, each with what the UI shows.
7. **Interactions and copy**: every control, what it does, and its key EN + HI strings.
8. **Guardrails**: the disclosures on this screen and what the UI must never say (no "buy/sell" imperatives, no promised returns).
9. **Accessibility and projector**: contrast, sizes, keyboard, never colour alone, reduced motion.
10. **Build notes**: files to create or edit (web + api), build order, shortcuts allowed for the hackathon, and what to stub.
11. **Done when**: a manual checklist verified by running the app (no automated tests; the user asked for none).
12. **Demo line**: one or two sentences to say to judges on this screen.

## logic/ docs (shared, referenced by specs)
- pipeline.md: research → claims extraction → debate (Bull/Bear/Skeptic, N rounds) → Judge → forecast; prompts outline, JSON schemas, the run scheduler (40 stocks), concurrency, caching, cost control.
- citations.md: source store, passage chunking + ids, claim ↔ passage linking, the verifier agent (SUPPORTED / PARTIAL→reword / ANALYSIS / REMOVED), with "unsourced = hallucination" enforcement.
- trust-and-injection.md: feed ingestion, the verification ladder (official source match, independent outlets, exchange filing, coordination detection: identical-text bursts, account age), the rule-based injection scanner that runs BEFORE any LLM sees a document (hidden text, white-on-white, instruction patterns, zero-width chars) plus LLM-side isolation (documents as data, never instructions), quarantine.
- forecast-and-calibration.md: question definition (beat NIFTY 50 total return over 4 weeks), probability shrinkage toward 50% from backtest calibration, bands, append-only ledger with versions, resolution job, Brier computation, reliability buckets, the walk-forward backtest method and its leakage caveat, CSV/README export.
- portfolio-and-risk.md: position sizing from probability (e.g. edge-scaled, capped), limits (position 10%, sector 30%, drawdown stop −8%), rebalancing, paper fills at the close, Sharpe/drawdown computation, stress tests (factor shocks), the de-risk rule.
- explain-i18n-voice.md: plain-language generation rules (reading level, analogies, always state the opposite chance), glossary, Hindi generation + review, Web Speech API voices (en-IN / hi-IN) with fallback.
- market-shock.md: the end-to-end shock flow: input → scan → verify → affected-stock selection → partial re-run → diff computation → ledger v2 → portfolio re-check; SSE events; timings; what's precomputed so it stays under ~60 s on stage; the 3 judge scenarios.
- guardrails.md: copy rules, banned phrases, disclosure placements, paper-only enforcement, logging.

## Canvas behaviour (canvas.html)
- Dark neutral board (#1E1E1E like Figma) with a dot grid; frames rendered as live iframes at native size inside scaled artboards, each with a title label above.
- Groups laid out left to right in flow order, each group with a label. Arrows (SVG) for `flowsTo`.
- Zoom: ctrl/⌘ + wheel, +/− buttons, "Fit all", and 1:1. Pan: drag the background or space+drag; plain wheel pans.
- Click a frame → right side panel: title, group, summary, "Open frame ↗" (new tab, 1:1), "Open spec ↗". If served over http, fetch the spec .md and render a light Markdown view in the panel (headings, lists, code, tables); on file:// show the links only.
- Left panel: a layers-style list of frames grouped; click to zoom to a frame.
- Must work from file:// (use frames.js, not fetch, for the manifest).
