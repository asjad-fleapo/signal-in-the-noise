# 04-research-verdict: HDFC Bank, the Judge's verdict
Frame: screens/04-research-verdict.html · Route: `/research/HDFCBANK?tab=verdict` (`/research/:ticker`) · Size: 1440×900

## 1. Purpose
- User need: "So what is the answer, how sure are you, and can I practise with it?" One number, said honestly, with its opposite, its range and a past check.
- Requirements served: 2 Debate (the Judge forms the thesis), 3 Forecast (62 out of 100, 4 weeks, against the Nifty 50), 4 Citations (receipts on the verdict, the claim support summary), 6 Risk (suggested size and the limit check before a paper trade), 8 Guardrails.
- Scoring:
  - Brier calibration (20%): the number shown is the committed ledger value after shrinkage, with its band and the backtest bucket for that range.
  - Citation faithfulness (20%): "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut".
  - Portfolio (15%): a position can only be added inside the 10% and 30% limits, and the check is visible before the click.
  - UX (15%): the 10×10 dot grid and "and 38 in 100 it won't".
- State drawn: before the shock, HDFC Bank not yet added by the user.

## 2. Entry and exit
- Entry: the tab or the button on 03-research-team, a direct link with `?tab=verdict`, "See why" from 15-portfolio holdings.
- Tab "The team's chat" → 03-research-team.
- Receipt chips on the verdict card → 05-receipt-sheet (`?receipt=S2`). "See all 6 receipts" → 05-receipt-sheet opened on S1 with its list of all receipts.
- "Explain it simply" → 17-explain-en (`/explain/HDFCBANK`). "हिंदी में समझिए" → 18-explain-hi (same route, sets the language to Hindi). "Listen" → 17-explain-en with `?listen=1`, which starts the voice.
- "Add to practice portfolio (paper)" → stays here, shows a toast with "View portfolio" → 15-portfolio.
- Back arrow → 02-home.

## 3. Layout and components
Header row (60 px) and tabs are the same as spec 03-research-team, with the second tab selected. Below it a grid `1fr 520px` with a 20 px gap (left 620 px).

| Region | Component | File | Props |
|---|---|---|---|
| Header, tabs, run chip | `StockHeader`, `ResearchTabs`, `RunStatusChip` | `src/components/research/` (see spec 03) | same |
| Left 1: Judge verdict card, indigo gradient, quote at 20 px, 2 large receipt chips | `VerdictCard` | `src/components/research/VerdictCard.tsx` | `verdict: Verdict`, `receipts: Receipt[]`, `runId`, `generatedAt`, `onReceipt` |
| Left 2: for and against, two columns, 3 points each | `ForAgainst` | `src/components/research/ForAgainst.tsx` | `forPoints: string[]`, `againstPoints: string[]` |
| Left 3: claim support summary with a stacked bar and 4 badges | `SupportStrip` | `src/components/research/SupportStrip.tsx` | `support: SupportSummary`, `receiptCount: number`, `onSeeAll` |
| Left 4: three link buttons, 44 px | `ExplainLinks` | `src/components/research/ExplainLinks.tsx` | `ticker` |
| Right 1: the chance card | `ChanceCard` | `src/components/ui/ChanceCard.tsx` | `forecast: Forecast`, `calibrationNote: Research["calibration_note"]`, `calibration: Calibration \| null` |
| inside: 10×10 grid, 12 px dots, 4 px gap | `DotGrid` | `src/components/ui/DotGrid.tsx` | `n: 62`, `was?: number`, `size: 12`, `gap: 4` |
| inside: honest range tile with a small range bar | `BandTile` | `src/components/research/BandTile.tsx` | `band: [number, number]`, `p: number` |
| inside: backtest tile and line | `BacktestTag` + text | `src/components/ui/BacktestTag.tsx` | none |
| inside: guardrail line | `GuardrailLine` | `src/components/ui/GuardrailLine.tsx` | `variant="forecast"` |
| Right 2: "Want to practise with it?" | `PracticeCard` | `src/components/research/PracticeCard.tsx` | `ticker`, `forecast: Forecast`, `verdict: Verdict`, `holding: Research["holding"]`, `portfolio: Portfolio` |
| inside: two limit meters, side by side | `Meter` | `src/components/ui/Meter.tsx` | `value`, `limit`, `state`, `label`, `detail` |
| inside: primary button 48 px and guardrail line | `button.btn-pri`, `GuardrailLine` | in `PracticeCard.tsx` | `variant="portfolio"` |
| Toast after adding | `Toast` | `src/components/ui/Toast.tsx` | `text`, `action` |

## 4. Data
| Endpoint (api-contract.md) | When | Field → UI |
|---|---|---|
| GET `/api/research/{ticker}` (#7) | on load, shared from cache with spec 03 | `verdict.text` → quote; `verdict.receipts` → chips S2, S6; `verdict.for_points`, `against_points` → the two lists; `support` → strip; `receipts.length` → "See all 6 receipts"; `forecast.p_yes` → 62 and the dot grid; `100 − p_yes` → 38; `forecast.band` → "55 to 68"; `forecast.question`, run `resolves_on` → the eyebrow date; `calibration_note` → "When we said 60–65, it happened 58 times in 100 (n=212)"; `verdict.suggested_weight_pct` → 6%; `holding` → button state |
| GET `/api/calibration/backtest` (#10) | on load, cached for the session (static JSON) | `brier`, `brier_baseline` → "Brier 0.236 vs 0.250 for a coin flip"; `from`, `to` → "Jan 2024 – Oct 2026"; `live_resolves_from` → "checked on 6 Jan 2027" |
| GET `/api/portfolio` (#16) | on load (shared with the shell) | `value` → the ≈ ₹ amount; `limits[position].limit` → 10; `limits[sector].limit` → 30; `sectors[]` → current Banking weight; `holdings[]` → current weight in this stock |
| POST `/api/portfolio/paper-trades` (#18), body `{ ticker, target_weight_pct, forecast_id }` | on the button | `200 { portfolio, trade }` → update the cached portfolio (sidebar card too) and show the toast; `422 { code, detail, max_allowed_pct }` → inline refusal, see states |

No polling. If `Research.status` is `running`, this tab shows the waiting state and relies on the page-level polling or SSE described in spec 03.

## 5. Logic
1. The number: always `forecast.p_yes` (integer, after shrinkage). Never show `p_raw`, never a decimal, never a % sign next to the big number. Method: logic/forecast-and-calibration.md.
2. Opposite: `100 − p_yes`, always in the same sentence: "62 in 100 chance it does better than the Nifty 50 in 4 weeks, and 38 in 100 it won't."
3. Dot grid: fills the first `p_yes` dots, left to right, top to bottom. One colour (indigo). `aria-label="62 of 100 dots filled"`.
4. Range tile: "55 to 68 in 100" from `band`. The bar marks `band[0]` to `band[1]` as a light segment and `p_yes` as a tick, on a 0 to 100 scale.
5. Backtest tile: text from `calibration_note` (`bucket`, `happened_pct`, `n`). It must carry the BACKTEST tag. If `n < 30`, show "Not enough past cases for this range yet." instead.
6. Backtest line: Brier and baseline from the calibration endpoint, then the fixed caveat. Never label any of this "accuracy" or "track record", and never show a live figure before 6 Jan 2027.
7. For and against: render at most 3 of each, in server order. They are plain restatements of checked claims, so they carry no separate chips; the receipts are one tab away.
8. Suggested size: `w = verdict.suggested_weight_pct` (6). Amount = `portfolio.start_value × w / 100`, rounded to the nearest ₹1,000 and shown with "≈" (≈ ₹60,000). Sizing rule itself: logic/portfolio-and-risk.md.
9. Limit check before the click, computed in the client for display and enforced again by the server:
   - `held` = current weight of this ticker in `portfolio.holdings` (0 if absent).
   - Position after = `w`. Meter fill = `w / 10`. "Fits" when `w ≤ 10`.
   - Sector after = current sector weight − `held` + `w`. Meter fill = that / 30. "Fits" when ≤ 30.
   - Drawdown stop: if `limits[drawdown].state = "breach"`, no adds are allowed at all.
   - The frame shows 6% of 10% and Banking at 27% of 30% after the trade. With `held = 6` (the run already sized it) Banking stays at 27; with `held = 0` the same 27 is 21 + 6. Label: "Banking stays 27%" when the sector total does not change, "Banking becomes 27%" when it does.
10. Button state: `holding` null or `holding.weight_pct < w` → "Add to practice portfolio (paper)". `holding.weight_pct ≥ w` → the button is replaced by a green row "In your practice portfolio · 6%" and a secondary link "Open portfolio".
11. On click: disable the button, POST with `target_weight_pct = w` and `forecast_id = forecast.id`. The fill price is the last close (paper fill at the close). On success: toast "Added on paper: HDFC Bank at 6%.", swap to the "In your practice portfolio" row.
12. The server never clamps silently. On 422 the card shows the server's `detail` and offers the allowed size: "Add 4% instead".

Must not get wrong: the big number, the sentence, the dot grid and the CSV export must all be the same integer.

## 6. States
| State | What the UI shows |
|---|---|
| Loading | Verdict card as an indigo block with 3 skeleton lines, a grey 10×10 grid with no filled dots, skeleton tiles, the button disabled. |
| Verdict not ready (`verdict = null`, status running) | Left: Judge avatar with typing dots, "The Judge is still listening. This takes about 10 seconds." Right: empty dot grid, no number. Link "Watch the team's chat". |
| Ready (the frame) | As drawn. |
| Already held | Button replaced by "In your practice portfolio · 6%" with a check icon. |
| Would break a limit (client check) | The failing meter turns red with a cross and "Too big", the button is disabled, and a line says "This would take Banking to 33%. The most that fits is 3%." with the button "Add 3% instead". |
| Server refuses (422) | Same layout as above, using `detail` and `max_allowed_pct`. Codes: `limit_position`, `limit_sector`, `drawdown_stop`. |
| Drawdown stop active | Card text: "The practice portfolio is paused. It fell 8% from its peak, so no new positions for now." No button. |
| Suggested size 0 (`suggested_weight_pct = 0`, chance near 50) | "The Judge suggests no position. The chance is too close to a coin flip." No button. |
| Trade request fails (network, 5xx) | Toast "Could not add it. Nothing was changed." The button is enabled again. |
| Revised by a shock (`forecast.version > 1`) | The number shows 54 with a struck "62" beside it, the grid uses `was=62` (8 ringed dots), a coral chip "v2 · after RBI news, 15:42" links to 12-shock-result-real, and the suggested size reads 3%. |
| Stale or failed research | Same chips and `StateCard` as spec 03. |
| Calibration endpoint fails | Hide the Brier line only. The tile from `calibration_note` still shows. |

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Verdict title | none | Judge's verdict · after hearing Bull, Bear and Skeptic · run #7, 15:30 IST | जज का फ़ैसला · Bull, Bear और Skeptic को सुनने के बाद · रन #7, 15:30 IST |
| Verdict chips | open receipt | Q2 results, p.7 · Analyst call, p.12 | Q2 नतीजे, पृ.7 · एनालिस्ट कॉल, पृ.12 |
| For title | none | What pushes the chance up | संभावना किससे बढ़ती है |
| Against title | none | What holds it back | संभावना को क्या रोकता है |
| Support title | none | Our checker re-read every receipt | हमारे जाँचकर्ता ने हर रसीद दोबारा पढ़ी |
| Support strip | none | 14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut | 14 दावे · 11 जाँचे · 1 के शब्द बदले · 1 राय · 1 हटाया |
| See all | open receipt sheet | See all 6 receipts | सभी 6 रसीदें देखिए |
| Explain links | go to `/explain/:ticker` | Explain it simply · हिंदी में समझिए · Listen | आसान भाषा में समझिए · हिंदी में समझिए · सुनिए |
| Chance eyebrow | none | Chance to beat the Nifty 50 · by 6 Jan 2027 | Nifty 50 से बेहतर करने की संभावना · 6 जन 2027 तक |
| Big number | none | 62 out of 100 | 100 में से 62 |
| Sentence | none | 62 in 100 chance it does better than the Nifty 50 in 4 weeks, and 38 in 100 it won't. | 100 में 62 संभावना है कि यह 4 हफ़्तों में Nifty 50 से बेहतर करेगा, और 100 में 38 बार ऐसा नहीं होगा। |
| Range tile | none | Honest range · 55 to 68 in 100 | ईमानदार दायरा · 100 में 55 से 68 |
| Backtest tile | none | BACKTEST · Past check · When we said 60–65, it happened 58 times in 100 (n=212). | BACKTEST · पुरानी जाँच · जब हमने 60–65 कहा, तो 100 में 58 बार ऐसा हुआ (n=212)। |
| Backtest line | none | BACKTEST Brier 0.236 vs 0.250 for a coin flip, Jan 2024 – Oct 2026. Backtests can flatter. This live forecast is checked on 6 Jan 2027. | BACKTEST Brier 0.236, सिक्का उछालने पर 0.250, जन 2024 – अक्टू 2026। बैकटेस्ट असल से बेहतर दिख सकते हैं। यह लाइव अनुमान 6 जन 2027 को जाँचा जाएगा। |
| Practice title | none | Want to practise with it? · PAPER | इसके साथ अभ्यास करना चाहेंगे? · PAPER |
| Suggested size | none | Judge suggests 6% (≈ ₹60,000 of practice money). | जज का सुझाव 6% (अभ्यास के पैसे में से ≈ ₹60,000)। |
| Meters | none | This stock 6% of 10% max · Fits / Banking stays 27% of 30% max · Fits | यह शेयर 6%, सीमा 10% · ठीक बैठता है / बैंकिंग 27% पर ही, सीमा 30% · ठीक बैठता है |
| Primary button | POST paper trade | Add to practice portfolio (paper) | अभ्यास पोर्टफ़ोलियो में जोड़िए (काग़ज़ी) |
| Success toast | "View portfolio" → `/portfolio` | Added on paper: HDFC Bank at 6%. · View portfolio | काग़ज़ पर जोड़ा गया: HDFC Bank, 6%। · पोर्टफ़ोलियो देखिए |
| Held row | go to `/portfolio` | In your practice portfolio · 6% | आपके अभ्यास पोर्टफ़ोलियो में · 6% |
| Refusal | add the allowed size | This would take Banking to 33%. The most that fits is 3%. · Add 3% instead | इससे बैंकिंग 33% हो जाएगा। ज़्यादा से ज़्यादा 3% बैठता है। · इसकी जगह 3% जोड़िए |

## 8. Guardrails
- Next to the number: "We teach, we don't tip. A chance, not a promise. Education, not investment advice."
- Next to the paper trade: "No real money. Ever. A practice trade at today's closing price." The PAPER tag sits beside the card title and "(paper)" is part of the button label, not a tooltip.
- The backtest figures always carry the BACKTEST tag and the sentence "Backtests can flatter."
- The opposite chance is always stated. Do not render the number without it.
- Never on this screen: "buy", "sell", "target price", "expected return", "upside", "guaranteed", "sure shot". The Judge's words are a thesis ("Modest edge"), not an instruction. `guardrails/copy_rules.py` checks `verdict.text` and both point lists before they are stored.
- The suggested size is described as a share of practice money. Do not show a rupee profit or loss projection for it.

## 9. Accessibility and projector
- Sizes: the big number is 64 px, the verdict quote 20 px, the sentence 15.5 px, the range 20 px, card titles 15 to 19 px, button 16 px, list text 13.5 px. Only tags, the backtest line and the guardrail lines are 11.5 to 12.5 px.
- Contrast: white on the indigo gradient passes AA at 20 px and at the 12.5 px subtitle (white at 80% on #3730A3 is above 4.5:1). Receipt chips on the indigo card keep their white fill.
- The dot grid is `role="img"` with a text label; the same fact is in the sentence beside it, so the grid is never the only carrier.
- The stacked support bar is `role="img"` with the full counts as its label, and the four badges repeat the counts in words with icons.
- Meters carry "Fits" or "Too big" with an icon. For and against lists use ▲ and ▼ icons plus their headings.
- Keyboard order: tabs, verdict chips, "See all 6 receipts", the three explain links, the Add button. The toast is `role="status"` and its action is reachable with Tab.
- Reduced motion: dots do not fill one by one, the number does not count up.

## 10. Build notes
Web, create:
- `src/components/research/{VerdictCard,ForAgainst,ExplainLinks,BandTile,PracticeCard}.tsx` (and reuse `SupportStrip` from spec 03 without `compact`)
- `src/components/ui/{ChanceCard,DotGrid,BacktestTag,Meter,Toast,GuardrailLine}.tsx`
- `src/lib/limits.ts`: `previewTrade(portfolio, ticker, sector, weightPct)` → `{ positionAfter, sectorAfter, positionOk, sectorOk, maxAllowedPct }`, used by `PracticeCard` and by spec 16
- `src/api.ts`: add `apiPost` next to the existing `apiGet`

Edit: `src/pages/Research.tsx` renders this panel when `tab === "verdict"`.

API:
- `agents/judge.py` returns `Verdict` and `p_raw`; shrinkage and the band are applied in the forecast step (logic/forecast-and-calibration.md) before the row is written to the ledger.
- `portfolio/sizing.py` computes `suggested_weight_pct`; `portfolio/limits.py` validates; `portfolio/book.py` records the paper fill; `routers/portfolio.py` exposes POST `/api/portfolio/paper-trades`.
- `routers/research.py` fills `calibration_note` by looking up the bucket for `p_yes` in `store/backtest.json`.

Order: `DotGrid` and `ChanceCard` first, then `VerdictCard`, then `SupportStrip` and `ForAgainst`, then `PracticeCard` with the POST.
Shortcuts allowed: "Add 3% instead" may be left out (show the refusal text only); the explain links can all go to `/explain/:ticker` without autoplay; no count-up animation.
Stub: `calibration_note` can come from the committed backtest JSON even before the live pipeline runs.

## 11. Done when
- [ ] `/research/HDFCBANK?tab=verdict` shows the indigo verdict with 2 receipt chips, and each chip opens the right receipt.
- [ ] The big number, the dot count (count the filled dots: 62), the sentence and the HDFCBANK row in `/api/export/forecasts.csv` all agree.
- [ ] The sentence includes "and 38 in 100 it won't".
- [ ] The range reads "55 to 68" and matches `band` in the API.
- [ ] The backtest tile and line both carry the BACKTEST tag, and nothing on the page claims a live result.
- [ ] The support strip reads "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut", and the bar segments are in the proportion 11 : 1 : 1 : 1.
- [ ] The practice card shows 6%, ≈ ₹60,000, and both meters say "Fits" with 6 of 10 and 27 of 30.
- [ ] Pressing "Add to practice portfolio (paper)" shows the toast, the card switches to "In your practice portfolio · 6%", and the sidebar practice-money card and `/portfolio` reflect the trade.
- [ ] Forcing a breach (set the size to 12% from the browser console or a test query) gets a 422 from the server and the plain refusal text, and nothing is added.
- [ ] After a Market Shock, the tab shows 54 with the old 62 struck, 8 ringed dots, and a 3% suggestion.
- [ ] Hindi toggle: every fixed label changes; "PAPER" and "BACKTEST" tags stay in Latin capitals.
- [ ] No "buy", "sell" or "target price" anywhere on the page.
- [ ] At 1440×900 nothing scrolls.

## 12. Demo line
"The Judge says 62 out of 100, and the screen says the other half out loud: 38 in 100 it won't. The range is 55 to 68, and in our backtest, when we said 60 to 65, it happened 58 times. If you want to practise, it suggests 6% of paper money and shows the two limits it must fit inside before you click."
