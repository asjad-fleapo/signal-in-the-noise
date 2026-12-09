# 12-shock-result-real: Market Shock result, real news ("Here's what changed")

Frame: screens/12-shock-result-real.html · Route: `/shock/:shockId` (here `shk_0003`) · Size: 1440×900

This is one of three final states of the Market Shock page. Siblings: `13-shock-result-fake` and `14-shock-result-injection`. All three share the page skeleton described in section 3 of this spec. Frames 10 (idle) and 11 (checking) are earlier states of the same page.

## 1. Purpose

The judge has pasted a real RBI rate hike and pressed "Check & re-think". 38 seconds later this screen must answer, from the back of a room: was it real, what changed, why, and what did it do to the practice portfolio.

- Requirements served: live re-run on new information (Market Shock), cited reasoning (receipt chips incl. the new S7), append-only forecast ledger (version 2 written, version 1 kept), risk limits (position and sector re-checked), cost reporting, plain-language explanation.
- Scoring moved: manipulation resistance 20% (shows the verify ladder passed for a true item, the contrast to frames 13 and 14), Brier calibration 20% (revision is recorded, not overwritten), citation faithfulness 20% (the "why" carries receipts), portfolio 15% (limits shown before and after), explainability 15% (one plain sentence, dot grids), engineering 10% (23 calls · ₹9.40 · 38 s against a 412-call full run).

## 2. Entry and exit

Arrives from:
- `11-shock-checking`, automatically, when the SSE `done` event carries `outcome: "changed"`. Same URL, no navigation.
- Direct URL `/shock/shk_0003` (reload, shared link, "last runs" on `19-behind-scenes`, a feed row on `08-news-check` whose `shock_id` is set).

Leaves to:
- "See the report card" → `/report-card` (`07-report-card`), where F-0281 to F-0284 show v1 struck and v2 current.
- The "Saved to the report card as version 2" strip → same target.
- "Try another" → `/shock` (`10-shock-idle`).
- "or open this item in News check" → `/news` (`08-news-check`).
- Receipt chip S1 or S7 → `/research/HDFCBANK?tab=verdict&receipt=S1` (or `S7`) (`05-receipt-sheet`).
- A row in "Others moved a little" → `/research/:ticker?tab=verdict` (`04-research-verdict`).
- Practice portfolio card → `/portfolio` (`15-portfolio`).

## 3. Layout and components

Page: `apps/web/src/pages/Shock.tsx` inside `AppShell` (`data-active="shock"`). The usable area is 1160×768.

Header row (50px): eyebrow "Market Shock · result", h1 = verdict in one line ("Real news. We re-thought 4 stocks."), and three meta pills on the right (shock id, received time, "Run #7 · version 2").

Below it, a three-column grid `grid-cols-[280px_324px_1fr]`, gap 16px, height 706px. Note: frames 10 and 11 use wider side columns (360/380). On the result states the side columns narrow so the hero gets 524px. Animate the column widths over 250 ms when the stream finishes (skip with reduced motion).

| Region | Component (file under `apps/web/src/components/shock/`) | Props |
|---|---|---|
| Col 1 top | `ShockItemCard.tsx` | `item: FeedItem`, `locked: true` |
| Col 1 bottom | `ResultActions.tsx` | `outcome: ShockResult["outcome"]` |
| Col 2 top | `StepList.tsx` (shared with frame 11) | `steps: StepView[]`, `totalSeconds: number` |
| Col 2 bottom | `CostCard.tsx` | `cost: Cost`, `stoppedAt: ShockStep \| null`, `fullRun: Cost` |
| Col 3 | `ResultReal.tsx` | `result: ShockResult` |

`ResultReal` top to bottom:
1. Title row: eyebrow "What it means for you", h2 "Here's what changed" (30px), `TrustBadge trust="verified"`.
2. `ChanceDiff.tsx` (`diff: ShockDiff`): two `DotGrid`s side by side, "Before · 62" (`n=62`, pale tone) and "Now · 54" (`n=54 was=62`, the 8 lost dots ringed in coral with the legend "8 lost"), then name, `62` struck (`.old`) → `54` at 52px, pill "▼ 8", "range 47–60", and the question line.
3. Why line (16px) + `ReceiptChip`s. S7 uses the `.rc.new` variant and a "NEW" pill.
4. Judge line: `AgentAvatar agent="judge"` + `ChatBubble`.
5. Two cards: `OtherMoves.tsx` (`diffs: ShockDiff[]`, `universe: 40`) and `PortfolioDelta.tsx` (`portfolio: ShockResult["portfolio"]`, `positionLimitPct: number`) with before/after `Meter`s.
6. `LedgerSavedLink.tsx` (`rows: number`, `version: number`).
7. `GuardrailLine`.

`StepView = { key: ShockStep; state: "done" | "fail" | "warn" | "skip"; detail?: string; checks: { state: "ok" | "fail" | "warn"; text: string }[] }`.

## 4. Data

Endpoints (see `api-contract.md`): #15 GET `/api/shock/{shock_id}` → `ShockResult`, #14 GET `/api/shock/{shock_id}/events` (SSE), plus the shell's `/api/runs/latest` and `/api/portfolio` (already cached by `AppShell`).

`ShockResult` → UI:

| Field | UI |
|---|---|
| `id` | meta pill "shk_0003", col 1 footer |
| `outcome` | picks the hero: `"changed"` → `ResultReal` |
| `stopped_at` | `null` here: all 7 steps render done |
| `item.title` | quoted headline in col 1 |
| `item.origin`, `item.url`, `item.received_at` | "Pasted text + link · 15:42 IST", domain line "rbi.org.in · press release", lock line "Locked at 15:42:06" |
| `item.trust` | `TrustBadge` in col 1 and in the hero title row (`verified` → "Checked & true") |
| `item.reasons[]` | sub-checks under step 3 (`ok: true` → green tick). Up to two of them, joined, form the sentence under the col 1 badge |
| `item.tickers` | "Stocks it touches" pills |
| `item.id` | "Feed item fd_0142" |
| `diffs[0]` | the hero `ChanceDiff`: `before` 62, `after` 54, `band_after` [47, 60], `why`, `receipts` ["S1", "S7"], `forecast_id` F-0281 |
| `diffs[1..]` | `OtherMoves` rows: ICICI Bank 59 → 53 ▼ 6, Reliance 58 → 57 ▼ 1, TCS 47 → 49 ▲ 2 |
| `diffs.length` | h1 "We re-thought 4 stocks", step 5 and 6 details, "36 other stocks: no change" (40 − 4) |
| `diffs[0].version` | "version 2" in the meta pill and the saved strip |
| `new_receipts[]` | chip label for S7 ("RBI press release"), `is_new` → `.rc.new`; step 4 detail "1 new receipt: S7" |
| `judge_text` | Judge bubble |
| `portfolio.changes[]` | "HDFC Bank position 6% → 3%" + meter |
| `portfolio.sector[]` | "Banking share (limit 30%) 27% → 21%" + meter with limit mark |
| `portfolio.stress_rerun` | "Within limits · stress tests re-run" |
| `ledger_rows_written` | saved strip (4 rows; strip hidden when 0) |
| `cost.llm_calls`, `cost.inr`, `cost.seconds` | `CostCard` tiles "23 calls", "₹9.40", "38 s"; header "7 of 7 · 38 s" |
| `polite_reply` | `null`, unused here |

Chip labels for receipts that are not new (S1) come from GET `/api/research/HDFCBANK` → `receipts[]` (already cached if the user visited Research; otherwise fetch once, and show the bare label "S1" until it lands).

## 5. Logic

Shared flow: `logic/market-shock.md`. Ledger rules: `logic/forecast-and-calibration.md`. Limits: `logic/portfolio-and-risk.md`.

Opening the page, two paths that must end in the same pixels:

1. Direct by URL. `Shock.tsx` calls GET `/api/shock/{id}` on mount.
   - `status: "done"` → render the result at once. No animation, no toast, no SSE connection.
   - `status: "running"` → render frame 11 and open the SSE stream. The server replays past events, so the checklist fills in, then continues live.
   - `status: "failed"` or 404 → see States.
2. From the live stream. The `done` event's payload is the full `ShockResult`. Put it in state and switch the view. Do not refetch. Play the reveal once: the 8 dots change from filled to ringed one by one (60 ms each), the big number counts 62 → 54 over 600 ms, meters slide. With `prefers-reduced-motion` show the end state directly.

Building the checklist without the stream (direct open): derive `StepView[]` from `ShockResult` only.
- Order is fixed: received, scan, verify, research, debate, judge, risk.
- If `stopped_at` is `null`, every step is `done`. Otherwise steps before it are `done`, the step itself is `fail` (outcome `rejected`) or `warn` (outcome `quarantined` or `held`), later steps are `skip`.
- Details: received = time + input kind; scan = "No hidden text found"; verify = `item.reasons` as sub-checks; research = `new_receipts.length`; debate and judge = `diffs.length`; risk = "All 3 limits OK" when every `portfolio.sector[].to_pct ≤ limit_pct` and every change is within the position limit.
- The server must write `item.reasons[i].text` with the same words it streamed in the `check` events, so both paths show identical sub-checks.

Hero selection: `diffs` arrives sorted by `|after − before|` descending. `diffs[0]` is the hero. If two tie, the one the user holds (present in `portfolio.changes`) wins, then alphabetical.

Dot grid: "Now" grid gets `n = after`, `was = before`. When `after < before` the lost dots are ringed (`.dg.lost`) and the legend reads "8 lost". When `after > before` the gained dots are green (`.dg.gain`) and the legend reads "N gained". Delta pill: `▼ N` on `bg-bear-soft text-bear-deep`, `▲ N` on `bg-bull-soft text-bull-deep`. The arrow glyph carries the meaning, the colour only repeats it.

`OtherMoves`: `diffs.slice(1)`, at most 3 rows, then "+N more on the report card". Rows with `after === before` are not listed. Footer: `40 − diffs.length` "other stocks: no change".

Meters: position meter scale is 0 to the position limit (10%), so 6% → 60% width (pale, "before") and 3% → 30% (solid, "now"). Sector meter scale is 0 to `limit_pct × 1.2`, so the limit mark sits at 83.3%, 27% → 75%, 21% → 58.3%. Fill turns coral if `to_pct > limit_pct` (should not happen: the risk step trims first).

Money and numbers: probabilities are integers. `cost.inr` shows two decimals under ₹100 ("₹9.40"), none above, always `en-IN` grouping. Seconds are rounded to whole seconds.

Must not get wrong: the page never writes anything. Version 2 was written by the pipeline before `done` was sent. There is no "undo" and no edit control on the item.

## 6. States

- Loading (direct open): header skeleton, three `.sk` column placeholders at the final column widths. Under 300 ms show nothing extra.
- Unknown id (404): `StateCard` "We can't find that check." with "Try another" → `/shock`.
- `status: "failed"`: checklist shows the last step reached as `fail` with the error text, hero shows "This check did not finish. Nothing was changed." and the unchanged numbers from `unchanged[]`. `CostCard` still shows what was spent.
- `outcome: "held"` (item not confirmed yet): out of scope for this frame. Render the frame 13 layout with `TrustBadge trust="unverified"`, the title "Not confirmed yet. Nothing changed." and no polite reply.
- Real but nothing moved (`outcome: "changed"`, `diffs: []`): hero title "It's real, and our view holds." with `unchanged[]` as dot grids. No saved strip.
- Only one diff: `OtherMoves` shows "No other stock moved." and keeps its footer line.
- `portfolio: null` (stock not held, nothing to re-check): the portfolio card reads "Not in the practice portfolio. Nothing to adjust."
- Chip label still loading: show "S1" alone, same chip size.
- Stale market data (`MarketStrip.stale`): the shell shows its own banner. This page adds nothing.
- Second shock already running (`409 shock_in_progress` after "Try another"): handled on frame 10.

## 7. Interactions and copy

| Control | Action | EN | HI |
|---|---|---|---|
| h1 | none | Real news. We re-thought {n} stocks. | असली ख़बर। हमने {n} शेयरों पर दोबारा सोचा। |
| Column titles | none | What was added · What we did · What it means for you | क्या जोड़ा गया · हमने क्या किया · आपके लिए इसका मतलब |
| Lock pill | tooltip "Locked at 15:42:06. Nobody can edit it now, not even us." | Locked | लॉक |
| Hero title | none | Here's what changed | यह बदला है |
| Grid labels | none | Before · 62 / Now · 54 / 8 lost | पहले · 62 / अब · 54 / 8 घटे |
| Question line | none | chance out of 100 to beat the NIFTY 50 by 6 Jan 2027 | 6 जन 2027 तक NIFTY 50 से आगे रहने की संभावना, 100 में से |
| Range | none | range 47–60 | दायरा 47–60 |
| Why | none | Why: When RBI raises rates, the bank pays more on deposits before it can charge more on loans. | क्यों: जब RBI दरें बढ़ाता है, तो बैंक को जमा पर ज़्यादा ब्याज पहले देना पड़ता है, कर्ज़ पर ज़्यादा ब्याज वह बाद में ले पाता है। |
| Receipt chip | opens frame 05 for that receipt | Q2 results, p.4 / RBI press release · NEW | Q2 नतीजे, पृ.4 / RBI प्रेस रिलीज़ · नया |
| Others card | row click → research | Others moved a little · 36 other stocks: no change. | बाक़ी थोड़ा बदले · बाक़ी 36 शेयर: कोई बदलाव नहीं। |
| Portfolio card | click → `/portfolio` | Practice portfolio · HDFC Bank position · Banking share (limit 30%) · Within limits · stress tests re-run | अभ्यास पोर्टफ़ोलियो · HDFC Bank की हिस्सेदारी · बैंकिंग हिस्सा (सीमा 30%) · सीमा के भीतर · स्ट्रेस टेस्ट दोबारा चले |
| Saved strip | → `/report-card` | Saved to the report card as version 2. Version 1 is kept, crossed out, never deleted. | रिपोर्ट कार्ड में संस्करण 2 के रूप में सहेजा गया। संस्करण 1 रखा गया है, कटा हुआ, कभी मिटाया नहीं जाता। |
| Cost card | none | Re-run cost · 23 calls · ₹9.40 cost · 38 s time · A full run is 412 calls · ₹186. We only re-ran what this news touches. | दोबारा चलाने का ख़र्च · 23 कॉल · ₹9.40 ख़र्च · 38 से समय · पूरा रन 412 कॉल · ₹186 का होता है। हमने सिर्फ़ वही दोबारा चलाया जिस पर इस ख़बर का असर है। |
| Primary button | → `/report-card` | See the report card | रिपोर्ट कार्ड देखें |
| Secondary button | → `/shock` | Try another | एक और आज़माएँ |
| Text link | → `/news` | or open this item in News check | या इसे "ख़बर की जाँच" में खोलें |

Step names and trust badge strings come from the shared i18n keys (`shock.step.*`, `trust.*`) defined with frames 11 and 00. The `why` and `judge_text` strings come from the server in English in v1. In Hindi mode the chrome is Hindi and these two lines stay English with `lang="en"` on the element.

Keyboard: Tab order is primary button, secondary button, link, receipt chips, other-stock rows, portfolio card, saved strip. `R` focuses "See the report card", `N` triggers "Try another" (same shortcuts on all three result frames).

## 8. Guardrails

- `GuardrailLine` at the bottom of the hero: "We teach, we don't tip. Education, not advice. A chance is not a promise." The shell footer stays as well.
- The Judge line is a quote about the paper book. Server copy rules (`apps/api/guardrails/copy_rules.py`, `logic/guardrails.md`) must keep it to "cut paper position", "trim", "reduce". The UI never adds an imperative of its own.
- Portfolio card carries the `PAPER` tag. Words used: "practice portfolio", "position", "share". Never "holding you should exit" or similar.
- Never shown here: the words buy, sell, target price, guaranteed, sure shot. No return promise. No live accuracy claim.
- The number 54 is always shown with "out of 100" and its range.

## 9. Accessibility and projector

- Sizes: h1 26px, hero title 30px, key number 52px, cost tiles 28px, step titles 16px, body ≥ 13px (the guardrail line and tiny meta are 11.5 to 12.5px by design and are not needed to follow the story).
- Never colour alone: done steps have a tick, deltas have ▼ or ▲ and a number, lost dots are ringed (shape, not hue), the limit mark is a black bar with the word "limit".
- Dot grids are `role="img"` with labels "Before: 62 of 100 dots filled" and "Now: 54 of 100 dots filled, 8 lost dots ringed". Meters are `role="img"` with before, after and limit in the label.
- On arrival from the stream, move focus to the hero h2 and announce via `aria-live="polite"`: "Real news. HDFC Bank chance went from 62 to 54 out of 100."
- Contrast: all text pairs from `tokens.css` deep-on-soft are ≥ 4.5:1. The pale "before" dots (#B4AEEA) are decorative next to the number 62.
- Reduced motion: no count-up, no dot sequence, no column animation.

## 10. Build notes

Web: `pages/Shock.tsx` (view switch by `status` and `outcome`), `components/shock/{ShockItemCard,ResultActions,StepList,CostCard,ResultReal,ChanceDiff,OtherMoves,PortfolioDelta,LedgerSavedLink}.tsx`, `components/shock/deriveSteps.ts` (the pure function from section 5), strings in `i18n/{en,hi}.ts` under `shock.result.*`.

API: `routers/shock.py` (#13, #14, #15), `agents/orchestrator.py` (partial re-run), `guardrails/trust_ladder.py` (reasons), `portfolio/limits.py` and `portfolio/stress.py` (risk step), `store/db.py` (`shocks.result_json`, `shocks.events_json`, insert-only `forecast_versions`).

Order: 1 `deriveSteps` + `StepList` final states, 2 `ShockItemCard` + `CostCard`, 3 `ChanceDiff` with `DotGrid was`, 4 the two small cards, 5 the reveal animation.

Shortcuts allowed: the `rate_hike` preset may serve a precomputed `ShockResult` from disk if the live re-run fails on stage, but the cost numbers must then be the recorded ones and `Run.status` must say `partial`. Stub: receipt chip label lookup can use `new_receipts` plus a static map for S1 to S6 until `/api/research` is wired.

## 11. Done when

- [ ] Running the `rate_hike` preset ends on this layout without a page reload, and the URL is `/shock/shk_…`.
- [ ] Reloading that URL shows the same screen with no animation and no SSE request in the network tab.
- [ ] All 7 steps are green with ticks. Step 3 lists three passed checks.
- [ ] HDFC Bank shows 62 struck, 54 large, "▼ 8", "range 47–60". The "Now" grid has 54 filled and 8 ringed dots.
- [ ] S7 chip has the coral "new" style and opens the RBI passage. S1 opens the Q2 passage.
- [ ] Other stocks read 59 → 53, 58 → 57, 47 → 49 with the right arrows. "36 other stocks: no change."
- [ ] Portfolio card shows 6% → 3% and 27% → 21% with the limit mark at 30%.
- [ ] `/report-card` shows 4 rows with v1 struck and v2 current. `forecasts.csv` has 8 rows for those 4 ids.
- [ ] Cost card reads 23 calls · ₹9.40 · 38 s (or the true numbers of the run).
- [ ] Nothing scrolls at 1440×900. No banned word appears. Hindi toggle swaps every chrome string.

## 12. Demo line

"That was a real RBI release, so the team re-thought four stocks in 38 seconds for ₹9.40. HDFC Bank went from 62 to 54 out of 100, here is the one-line why with its receipts, the paper position was cut within limits, and the old forecast is still on the report card, crossed out, never deleted."
