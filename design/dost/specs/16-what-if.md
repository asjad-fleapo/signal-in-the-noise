# 16-what-if: What if…? stress tests
Frame: screens/16-what-if.html · Route: `/portfolio/what-if` · Size: 1440×900

## 1. Purpose
- User need: "What happens to my practice money on a bad day?" Four ready-made bad days, each with one number, plus a way to make your own. For the one test that crosses the stop, the screen shows what the practice portfolio rule would do about it.
- Requirement served: 6 (risk: stress test, drawdown limit). Also 7 (explain simply: "RBI raises rates by 0.5%" before "Repo +50 bps") and 8 (guardrails).
- Scoring it moves: portfolio Sharpe and drawdown (15%). It shows judges that the −8% stop is a working rule with a concrete plan, not a label. It helps explainability and UX (15%) because a breach is explained in three steps: how far, which stocks, what the rule does. The custom row lets a judge try their own shock live.

## 2. Entry and exit
Arrive from:
- 15-portfolio, sub-nav "What if…?".
- 12-shock-result-real, the line "What if tests re-run" (deep link `/portfolio/what-if?key=repo_50`).
- 02-home, practice portfolio card, "What if…?" link.

Leave to:
- Sub-nav "Overview": `/portfolio` (15-portfolio).
- A stock name in "Hardest-hit holdings" or in the plan: `/research/:ticker` (03-research-team).
- No other exits. "Run what-if" stays on the page and adds a fifth card.

URL state: `?key=nifty_10` selects a card. Default selection: the first preset with `breaches_stop: true`, otherwise the first preset.

## 3. Layout and components
Page file: `apps/web/src/pages/WhatIf.tsx`. Usable area 1160×768. Heights: header 56, gap 14, scenario cards 132, gap 14, detail 428, gap 14, custom row 110. Total 768.

1. Header (56). Eyebrow "Practice money · paper only", `h1` "What if…?", a pill with the `.lv` tag: "Stress tests on today's practice book · ₹10,01,240 · 9 Dec 2026, 15:30". Right: `PortfolioTabs` with `active="what-if"`.
2. Scenario cards (132). `StressCard` (`src/components/portfolio/StressCard.tsx`), four in a grid.
   - Props: `result: StressResult`, `plainLabel: string`, `selected: boolean`, `onSelect()`.
   - Content: plain label (15px bold), technical label (12.5px), result (34px), state pill. The selected card has a 2px indigo border, a soft ring, `aria-pressed="true"` and the words "Showing below".
3. Detail panel (428). `StressDetail` (`src/components/portfolio/StressDetail.tsx`, props `result: StressResult`, `portfolio: Portfolio`). Title "If NIFTY 50 falls 10%, here is what happens to the practice book". Three columns, 330px, 330px and the rest:
   - `FallBar` (`src/components/portfolio/FallBar.tsx`, props `beforePct`, `afterPct: number | null`, `stopPct`). The 46px number, "about ₹84,100 of practice money", the breach pill, two bars on a 0 to −10% scale (before the plan, after the plan) crossed by one black stop mark with a label, one plain sentence, then `GuardrailLine`.
   - `WorstHit` (`src/components/portfolio/WorstHit.tsx`, props `worst: { ticker; pct }[]`, `holdings: Holding[]`, `totalPct`). Table: Stock (with its share), Falls, Cost in points with a small bar. Then "Other N stocks", "Cash", "Whole book".
   - `DeRiskPlan` (`src/components/portfolio/DeRiskPlan.tsx`, props `plan: StressResult["plan"]`, `cashFromPct`, `cashToPct`, `beforePct`, `afterPct`, `sectorNote?: string`). Tinted box titled "What the practice portfolio rule would do", one sentence, a Before → After table (each row with the change in words: "trim 2.0", "raise 12"), and a result box: old number struck through, new number, state pill.
4. Custom row (110). `CustomStress` (`src/components/portfolio/CustomStress.tsx`, props `sectors: string[]`, `busy: boolean`, `onRun(shocks)`). Four labelled range inputs (NIFTY 50 moves, RBI repo rate, Rupee vs dollar, One sector with a sector select) and the primary button "Run what-if".

Shell: `AppShell`, `Sidebar`, `TopBar`, `GuardrailFooter`.

## 4. Data
| Call | When | Used for |
|---|---|---|
| `GET /api/portfolio/stress` (§19) → `{ as_of, results: StressResult[] }` | on load, and again when `Portfolio.value` or holdings change (after a shock or a paper trade) | the four cards and the detail |
| `GET /api/portfolio` (§16) → `Portfolio` | on load (shared cache with 15) | header value, holdings' names, weights and sectors, `cash_pct`, the stop from `limits[key="drawdown"].limit` |
| `POST /api/portfolio/stress` (§19) body `{ label?, shocks }` → `StressResult` | on "Run what-if" | the fifth card |

Field to UI mapping:
- `StressResult.key` → card identity (`repo_50`, `nifty_10`, `it_15`, `inr_5`). `label` → the technical line. The plain label comes from `i18n` by key (table in section 7).
- `portfolio_pct` → the big number, one decimal, with a sign. `breaches_stop` → pill.
- `worst[]` → rows in "Hardest-hit holdings". Share and name come from `Portfolio.holdings`. Cost = `weight_pct × pct / 100`, two decimals.
- `plan[]` → rows in the plan. `plan_text` → `aria-label` of the plan and the spoken summary for the top-bar Listen button.
- `as_of` → the header pill time.

## 5. Logic
The model is in logic/portfolio-and-risk.md §7. The page does no stress maths except the small sums below.

1. Card state, from `portfolio_pct` and `breaches_stop`:
   - `breaches_stop` true → red pill, "!" icon, "Crosses the −8% stop".
   - not breached and `portfolio_pct < 0` → green pill, tick, "Inside the stop".
   - `portfolio_pct ≥ 0` → green pill, tick, "Small gain" (or "No change" at exactly 0.0).
2. `breaches_stop` is computed by the API as `current drawdown_pct + portfolio_pct ≤ −8.0`. The UI must not recompute it.
3. Rupee figure: `round(Portfolio.value × |portfolio_pct| / 100, −2)` → "about ₹84,100".
4. Overshoot: `|portfolio_pct + drawdown_pct| − 8` → "by 0.4 pts".
5. Bar scale: 0 at the left, −10% at the right, wider if the fall is bigger than 10 (use `max(10, ceil(|pct|))`). Fill width = `|pct| / scale`. Stop mark at `8 / scale` (80%). The "before" bar is red when it crosses the mark. The "after" bar is green when it stays inside.
6. Worst-hit table: rows from `worst[]` (the API sends the 3 holdings with the largest fall). "Other N stocks" cost = `portfolio_pct − Σ cost of the listed rows`, and its "Falls" cell is that cost divided by the summed weight of those stocks. Cash is always 0. The last row repeats the total to two decimals (−8.38) so the sum is visible.
7. Plan rows: render `plan[]` in the order sent, keeping only rows where `from_pct − to_pct ≥ 0.1`. Cash row: from `Portfolio.cash_pct`, to `cash_pct + Σ(from_pct − to_pct)`. Sector note: recompute the largest sector weight after the plan from holdings and plan ("Banking 27% → 20.2%").
8. After-plan result (−6.9%) comes from `StressResult.after_plan_pct` (contract addition, see section 10). Until it exists, hide the "after the plan" bar and the result box number rather than guessing.
9. Frame values for the NIFTY −10% plan: SBI 5.0 → 3.0, Axis Bank 4.5 → 2.7, L&T 7.4 → 4.4, ICICI Bank 7.5 → 4.5, Reliance 9.2 → 7.0, cash 18 → 30, result −8.4% → −6.9%. Rule as drawn: walk the holdings from the most market-sensitive (highest beta) down, trim each by 40% of its weight, stop when cash reaches 30%, the last trim is partial. With the design betas in logic/portfolio-and-risk.md this gives exactly these numbers.
   Open point for the lead: logic/portfolio-and-risk.md §7 currently describes a different plan (scale every holding by the same factor, cash 18% → 31.7%, result −7.0%). The screen renders whatever `plan[]` the API returns, so either rule works with this layout. Pick one and make the logic doc and `stress.py` agree with it.
10. Nothing on this page trades. The plan is a what-if. It is only acted on if the real drawdown stop triggers (logic/portfolio-and-risk.md §6).
11. Custom scenario mapping to the request body:
    - NIFTY slider (−20 to +10, step 1) → `shocks.nifty_pct`.
    - Repo slider (−100 to +100, step 25) → `shocks.repo_bps`.
    - Rupee slider (−10 "weaker" to +10 "stronger", step 1) → `shocks.usdinr_pct = −value`. A weaker rupee is a positive `usdinr_pct`.
    - Sector select + slider (−30 to +30) → `shocks.sector = { [name]: value }`, omitted at 0.
    - `label` is built from the non-zero inputs: "NIFTY −5%, repo +25 bps, rupee −2%, IT −10%".
    - If every input is 0 the button is disabled.
12. The custom result becomes a fifth card, selected, and the four presets shrink to share the row (5 columns). A new run replaces the previous custom card.

## 6. States
- Loading: four skeleton cards and a skeleton detail panel. The custom row is usable only after the presets load.
- No holdings (cash 100%): cards show "0.0%" and "No change". Detail shows a `StateCard`: "The practice book is all cash, so nothing moves. Come back after the first run."
- Error on GET: `StateCard` "We could not run the what-if tests. Try again." with retry. The custom row is disabled.
- Selected card does not breach (for example Repo +50 bps): the third column changes to a calm box: tick, "Inside the stop. The rule would do nothing.", and the bar shows only the "before" bar in indigo. `plan` is null.
- Custom run in flight: button shows a spinner and "Running…", sliders locked. Typical time is under 1 s (no LLM call).
- Custom run error 422 (bad range or unknown sector): inline message under the row with `detail` from the API.
- Drawdown stop already active in the live book: a red banner under the header: "The −8% stop is already on in the practice book." The cards still work.
- Stale prices: small note in the header pill "prices from 15:10, may be old".
- Portfolio changed since `as_of` (after a shock): refetch silently, and show a toast "What-if tests re-run on the new book."

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Scenario card | select, update detail, set `?key=` | (card) | (card) |
| Selected marker | none | Showing below | नीचे दिख रहा है |
| Stock name | go to `/research/:ticker` | (name) | (name) |
| Sliders | set values | NIFTY 50 moves · RBI repo rate · Rupee vs dollar · One sector | NIFTY 50 में बदलाव · RBI रेपो दर · डॉलर के मुक़ाबले रुपया · एक सेक्टर |
| Primary button | POST custom stress | Run what-if | आज़माकर देखिए |
| Sub-nav | switch view | Overview · What if…? | सारांश · अगर ऐसा हो तो…? |

Preset labels by key:
| key | EN plain | EN technical | HI plain |
|---|---|---|---|
| `repo_50` | RBI raises rates by 0.5% | Repo rate +50 bps | RBI ब्याज दर 0.5% बढ़ाए |
| `nifty_10` | NIFTY 50 falls 10% | Whole market −10% | NIFTY 50 10% गिरे |
| `it_15` | IT stocks fall 15% | IT sector −15% | IT शेयर 15% गिरें |
| `inr_5` | Rupee weakens 5% | INR −5% against the dollar | रुपया 5% कमज़ोर हो |

Key strings:
- State pills: "Inside the stop" / "रोक के अंदर". "Crosses the −8% stop" / "−8% की रोक पार". "Small gain" / "थोड़ा फ़ायदा".
- Detail title: "If NIFTY 50 falls 10%, here is what happens to the practice book" / "अगर NIFTY 50 10% गिरे, तो अभ्यास खाते का क्या होगा". Side note: "A “what if” is a made-up test, not a forecast." / "“अगर ऐसा हो” एक बनावटी जाँच है, अनुमान नहीं।"
- Column heads: "How far it would fall" / "कितनी गिरावट आएगी". "Hardest-hit holdings" / "सबसे ज़्यादा चोट किन शेयरों को". "What the practice portfolio rule would do" / "अभ्यास पोर्टफ़ोलियो का नियम क्या करेगा".
- Plan sentence: "A rule on practice money, not advice. It trims the most market-sensitive positions first, until cash is 30%." / "यह अभ्यास के पैसे का नियम है, सलाह नहीं। यह बाज़ार के साथ सबसे ज़्यादा हिलने वाले हिस्से पहले घटाता है, जब तक नकद 30% न हो जाए।"
- Plan words: "trim 2.0" / "2.0 घटाएँ", "raise 12" / "12 बढ़ाएँ", "Same market fall, after the plan" / "वही गिरावट, योजना के बाद".
- Custom row: "Build your own" / "अपना बनाइए". "Move the sliders, then run it on today's practice book. The maths uses simple hand-set sensitivities, so read results as rough." / "स्लाइडर खिसकाइए, फिर आज के अभ्यास खाते पर चलाइए। हिसाब मोटे अनुमान पर है, नतीजे को मोटा ही समझिए।"

## 8. Guardrails
- Shown: `GuardrailLine` in the first column ("Practice money only. A what-if is a made-up bad day, not a prediction and not advice."), the header eyebrow, the plan sentence "A rule on practice money, not advice.", and the shell footer.
- The plan is always in the third person and conditional: "the rule would trim". Never "you should", "reduce your", "sell", "exit", "move to cash now".
- A what-if is never called a forecast, and never given a probability.
- The positive case (+0.6%) says "Small gain", never "profit" or "opportunity".
- No button applies the plan from this screen. logic/portfolio-and-risk.md §7 mentions an "Apply to practice portfolio" action. It is not in the frame, because a one-tap "do what the rule says" reads like advice. If the lead wants it, add it as a secondary button inside the plan box, labelled "Apply to practice portfolio (paper)", calling `POST /api/portfolio/paper-trades` per row.

## 9. Accessibility and projector
- Sizes: card numbers 34px, detail number 46px, after-plan number 28px, labels 15px, table text 13.5px.
- Never colour alone: every pill has an icon and words. The two bars carry text labels inside them ("before the plan −8.4%", "after the plan −6.9%"). The stop mark is labelled "Stop −8%". The old result is struck through as well as greyed.
- Cards are `<button aria-pressed>`. Arrow keys move between cards, Enter selects. The detail panel has `aria-live="polite"` so a selection change is announced by its title.
- Bars: `role="img"` with a full sentence. Tables are real tables.
- Sliders are native `<input type="range">` with a visible label and the current value next to it, plus `aria-valuetext` ("minus 5 percent").
- No motion needed. If bars animate on selection, keep it under 200 ms and skip with `prefers-reduced-motion`.

## 10. Build notes
Web, create: `pages/WhatIf.tsx`, `components/portfolio/{StressCard,StressDetail,FallBar,WorstHit,DeRiskPlan,CustomStress}.tsx`. Reuse `PortfolioTabs` and `GuardrailLine`. Route in `src/main.tsx`. Strings under `whatif.*` in `i18n/{en,hi}.ts`.

API, create: `portfolio/stress.py` (betas, sensitivity tables, presets, plan), routes in `routers/portfolio.py`. Keep `fixtures/portfolio/design_book.json` so the four preset numbers (−3.1, −8.4, −2.9, +0.6) can be checked by running the function once.

Contract additions used by this frame:
- `StressResult.after_plan_pct: number | null`, the scenario result if the plan were applied (−6.9). Null when `plan` is null.

Build order: 1) `GET /api/portfolio/stress` with the four presets, 2) cards and selection, 3) `FallBar` and `WorstHit`, 4) `DeRiskPlan`, 5) custom row and POST, 6) states.

Shortcuts allowed: betas from a JSON computed once. Hand-set sensitivity tables. The custom row may send only `nifty_pct` and `repo_bps` in a first pass, with the other two sliders disabled and labelled "soon". The fifth card may replace the detail selection without the 5-column reflow (put it in the detail panel only).

Stub until ready: `after_plan_pct` (hide the after bar), the "tests re-run" toast.

## 11. Done when
- [ ] `/portfolio/what-if` loads with "Practice portfolio" active in the sidebar and the "What if…?" tab pressed.
- [ ] Four cards show a plain label, a technical label, a signed percentage and a word state. With the design book they read −3.1%, −8.4%, −2.9%, +0.6%.
- [ ] The card that crosses the stop says so in words with an icon, and is selected on load.
- [ ] Clicking another card updates the detail panel and the URL (`?key=`). Reloading keeps the selection.
- [ ] The detail bar shows the fall against a labelled stop mark at −8%.
- [ ] The hardest-hit rows plus "Other stocks" plus cash add up to the whole-book number.
- [ ] The plan lists before and after for each trimmed position and for cash, and the weights after the plan plus cash still add up to 100%.
- [ ] For a scenario that stays inside the stop, the plan box says the rule would do nothing.
- [ ] Moving a slider and pressing "Run what-if" calls `POST /api/portfolio/stress` and shows the result as a new selected card in about a second. All-zero inputs disable the button.
- [ ] After a paper trade or a Market Shock changes the book, reopening this page shows different numbers (they are computed, not copied).
- [ ] The words "sell", "buy", "you should" do not appear. The plan is worded as what the rule would do.
- [ ] हिं switches all labels. At 1440×900 nothing scrolls or overflows.

## 12. Demo line
"Here are four bad days. If the whole market fell 10%, our practice book would fall 8.4%, which crosses our own stop at minus 8. So the rule would trim the positions that swing the most, raise cash to 30%, and the same fall becomes 6.9%. You can drag these sliders and run your own."
