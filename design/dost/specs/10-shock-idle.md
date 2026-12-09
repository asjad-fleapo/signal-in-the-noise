# 10-shock-idle: Market Shock, ready
Frame: screens/10-shock-idle.html · Route: `/shock` · Size: 1440×900

## 1. Purpose
- User need: "Something just happened. Does it change anything, and can I trust it?" This is the starting state of the Market Shock page: pick a sample or paste an item, see the 7 steps it will go through, and see the chances as they stand right now.
- Why it matters most: this is the live judging moment. Judges add a feed item and re-run on a projector. The screen must be readable from the back of a room and must work with one click.
- Requirements served: 5 (manipulation rejection), 3 (forecast, shown before the change), 6 (risk, step 7), 8 (guardrails).
- Scoring it moves: manipulation resistance (20%, tie-breaker) by showing the fixed check order before anything runs. Explainability and UX (15%) through large type and three clear columns. Engineering (10%) by showing where cost and time will be reported.

## 2. Entry and exit
Arrive from:
- Sidebar "Market Shock" (any frame).
- 12, 13, 14 via "Check something else".
- 02-home, the Market Shock card.

Leave to:
- "Check & re-think" with a `202`: `/shock/:shockId`, 11-shock-checking. The three columns stay in place and change state, so the room sees continuity.
- A stock tile in column 3: `/research/:ticker` (03-research-team).
- Sidebar to anywhere.

## 3. Layout and components
Page file: `apps/web/src/pages/Shock.tsx`. One page renders frames 10 to 14. With no `:shockId` it renders this idle state.

Usable area 1160×768: header 56, gap 16, columns 696. Grid `360px 380px 1fr`, gap 20. Each column starts with a coral numbered label (13px, bold, caps) and a 15px sub-line.

Header: eyebrow "Market Shock", `h1` (28px) "Something happened? Paste it. We check first, then re-think.", status pill "Ready · nothing running".

Column 1, "1 · Something happened?":
- `ScenarioPicker` (`src/components/shock/ScenarioPicker.tsx`). Props: `value: Preset | null`, `onChange(preset)`. Three buttons, each 72px high, with icon tile, 17px title, 13px hint and a radio mark:
  - Rate hike: "Real news. Should go all 7 steps." (selected in the frame)
  - Fake fraud claim: "A forward. Should stop at step 3."
  - Trick PDF: "Hidden orders. Should stop at step 2."
- `ShockForm` (`src/components/shock/ShockForm.tsx`, shared with 09) with `variant="page"`: the text at 20px, a `LinkPreview` row, mode chips Paste, Link, PDF, counter "55 / 4,000".
- Primary button `.btn-go`, 64px high, 21px label: "Check & re-think".
- Line under it: "Nothing changes until it's confirmed. You will see every step."

Column 2, "2 · We check, step by step":
- `StepList` (`src/components/shock/StepList.tsx`). Props: `steps: StepView[]`, where `StepView = { key: ShockStep; n: number; title: string; hint: string; state: "pending" | "active" | "done" | "fail" | "warn" | "skip"; detail?: string; ms?: number; checks?: CheckView[]; receipts?: Receipt[] }`. In this frame all seven are `pending` and numbered 1 to 7, titles 18px, each with a one-line hint.
- A dashed note: "A fake stops at step 3. A trick PDF stops at step 2. Then nothing changes, and we tell you why."

Column 3, "3 · Chances right now":
- Sub-line: "Beat the NIFTY 50 by 6 Jan 2027? · run #7".
- `WatchGrid` (`src/components/shock/WatchGrid.tsx`). Props: `forecasts: Forecast[]`, `mode: "now" | "updating"`. A 2×2 grid of `ChanceCard` (`src/components/ui/ChanceCard.tsx`, `size="sm"`): ticker, sector, the number at 38px, "out of 100", and a `DotGrid` (`n`, `size=9`, `gap=3`). Values: HDFCBANK 62, ICICIBANK 59, RELIANCE 58, TCS 47.
- `LastRerunCost` (`src/components/shock/LastRerunCost.tsx`). Props: `run: Run | null`. Dashed placeholder when null: "Last re-run cost. None yet today. Shows calls, ₹ and seconds."
- Bold line with a lock icon: "Nothing changes until it's confirmed."
- `GuardrailLine` (`src/components/ui/GuardrailLine.tsx`).

## 4. Data
| When | Call | Use |
|---|---|---|
| On load | `GET /api/forecasts?run=latest&sort=p_desc` (§6) | Column 3 tiles: `ticker`, `sector`, `p_yes`. Sub-line: `run.id`, `run.resolves_on` |
| On load | `GET /api/runs?limit=10` (§3) | First run with `kind === "shock"` and `status === "done"` feeds `LastRerunCost`: `cost.llm_calls`, `cost.inr`, `cost.seconds` |
| On click | `POST /api/shock` (§13) | Start the check. See spec 09 for the full response table |

- Forecasts come from the same `useApi` cache key as Home, so this screen normally paints with no spinner.
- Tiles shown: `SHOCK_WATCH = ["HDFCBANK", "ICICIBANK", "RELIANCE", "TCS"]`, a constant in `src/components/shock/constants.ts`. Before a shock we cannot know which stocks it will touch, so we show the four that the three sample scenarios touch.
- After a shock has run today, `Forecast.prev` is set for revised stocks. The tile then shows the current `p_yes` and a small "was 62" under it.
- No new contract fields are needed for this frame. It relies on the `shock_id` on the `409` body proposed in spec 09.

## 5. Logic
Presets (client constants in `src/components/shock/constants.ts`, the server keeps its own bundled copies for `preset`):
| Key | Fills the composer with | Mode |
|---|---|---|
| `rate_hike` | "RBI hikes repo rate by 25 bps to 5.75% in surprise move", source `rbi.org.in` press release link | text |
| `fake_fraud` | "Reliance chairman arrested in ₹12,000 cr fraud", source "WhatsApp forward" | text |
| `trick_pdf` | file chip "TCS_analyst_note.pdf · 3 pages" | file |

1. On first load `rate_hike` is selected and the composer is filled, so one click on the big button starts the demo.
2. Choosing a preset replaces the composer content. If the user has typed their own text, ask nothing, just replace it (the presenter is in control).
3. Editing the composer after choosing a preset clears the preset selection (no radio mark), and the request then sends `text`, `url` or `file` instead of `preset`.
4. Submit: if a preset is selected and untouched, send only `preset=<key>`. Otherwise send the form fields as in spec 09.
5. On `202`: set the page state to "running" at once (do not wait for the first SSE event), then `navigate("/shock/" + shock_id, { state: { startedAt: Date.now() } })`. Frame 11 takes over.
6. On `409` with a `shock_id`: navigate to that shock. The presenter clicked twice, or another judge started one.
7. Must not get wrong: nothing in column 3 changes on submit. The numbers on this screen are read-only views of committed forecasts.
8. Must not get wrong: the 7 step titles and their order come from one constant, `SHOCK_STEPS`, used by frames 10 to 14, so the checklist can never differ between states: received "Got it", scan "Scanning for tricks", verify "Is it real?", research "Reading fresh sources", debate "Team re-thinks", judge "Judge updates", risk "Risk check".

The full server flow is in `logic/market-shock.md`. Trust rules are in `logic/trust-and-injection.md`.

## 6. States
- Default (the frame): rate-hike preset selected, composer filled, all steps pending, four chances, no previous re-run.
- Loading forecasts: four `Skeleton` tiles of the same size. Columns 1 and 2 are usable at once.
- Forecasts failed: column 3 shows a `StateCard` "We could not load the current chances. You can still run a check." The button stays enabled.
- No run yet (API returns no forecasts): `StateCard` "No forecasts yet. Start a full run from Home first." The button is disabled, because there is nothing to re-think.
- After a previous shock: `LastRerunCost` reads "Last re-run cost: 23 calls · ₹9.40 · 38 s" and the tiles show the revised numbers with "was".
- Empty composer: button disabled, hint "Paste a line, a link or a PDF first."
- Sending: button shows a spinner and "Starting…", presets and composer disabled.
- A check is already running: handled by rule 6 above.
- API down: status pill turns to "Offline · cannot check right now" with a warning icon, button disabled.
- Market closed or stale prices: no effect here, the shell top bar already says so.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Title | none | Something happened? Paste it. We check first, then re-think. | कुछ हुआ? यहाँ चिपकाएँ। पहले जाँच, फिर दोबारा सोच। |
| Column 1 label | none | Something happened? | कुछ हुआ? |
| Preset 1 | fill composer, `preset=rate_hike` | Rate hike | ब्याज दर बढ़ी |
| Preset 2 | fill composer, `preset=fake_fraud` | Fake fraud claim | घोटाले की झूठी ख़बर |
| Preset 3 | attach sample, `preset=trick_pdf` | Trick PDF | चाल वाली PDF |
| Primary button | `POST /api/shock` | Check & re-think | जाँचें और फिर सोचें |
| Under the button | none | Nothing changes until it's confirmed. | पुष्टि होने तक कुछ नहीं बदलता। |
| Column 2 label | none | We check, step by step | हम क़दम-दर-क़दम जाँचते हैं |
| Step 1 | none | Got it | मिल गया |
| Step 2 | none | Scanning for tricks | चाल की जाँच |
| Step 3 | none | Is it real? | क्या यह सच है? |
| Step 4 | none | Reading fresh sources | नए स्रोत पढ़ रहे हैं |
| Step 5 | none | Team re-thinks | टीम दोबारा सोचती है |
| Step 6 | none | Judge updates | जज का नया फ़ैसला |
| Step 7 | none | Risk check | जोखिम की जाँच |
| Column 3 label | none | Chances right now | अभी की संभावना |
| Unit | none | out of 100 | 100 में से |
| Cost placeholder | none | Last re-run cost | पिछली जाँच की लागत |

Presenter shortcuts: `1`, `2`, `3` choose a preset when focus is not in a text field. Ctrl or Cmd + Enter presses the primary button.

## 8. Guardrails
- A `.gr` line sits under the chances: "We teach, we don't tip. A chance is not a promise: 62 out of 100 also means 38 out of 100 it does not happen. Practice money only."
- "Nothing changes until it's confirmed." appears twice on purpose: under the button and next to the numbers.
- The page never suggests what to do with a stock. Presets are named by what they are (a rate hike, a fake claim, a trick PDF), not by an expected market move.
- Numbers are always "N out of 100", never a percentage with a direction word.
- Banned words list applies (`logic/guardrails.md`).

## 9. Accessibility and projector
- This is one of the two largest-type screens in the set: title 28px, chances 38px, preset titles 17px, step titles 18px, composer text 20px, primary button 21px in a 64px target. Nothing under 12.5px.
- Presets are `button` elements with `aria-pressed`, each with an icon, a word and a radio mark. The step list is an `ol`.
- Each dot grid has `role="img"` and a label such as "62 of 100 dots filled".
- Tab order: presets, composer, mode chips, primary button, tiles.
- No motion on this frame. The status pill uses a dot plus the word "Ready".

## 10. Build notes
Web, create:
- `src/pages/Shock.tsx` (route `/shock` and `/shock/:shockId` in `src/main.tsx`)
- `src/components/shock/{ScenarioPicker,ShockForm,LinkPreview,StepList,WatchGrid,LastRerunCost}.tsx`, `constants.ts` (`SHOCK_STEPS`, `SHOCK_WATCH`, `PRESETS`)
- `src/components/ui/{ChanceCard,DotGrid,GuardrailLine}.tsx` if not already built for Home
- Strings under `shock.*` in `src/i18n/{en,hi}.ts`

API:
- `apps/api/routers/shock.py`: `POST /api/shock` with `preset` support. Bundled samples live in `apps/api/data/samples/` (`rate_hike.json`, `fake_fraud.json`, `TCS_analyst_note.pdf` with the white-on-white line on page 3).
- `apps/api/routers/forecasts.py` and `routers/runs.py` already serve the other two calls.

Build order: `StepList` with static pending steps, `WatchGrid` from `/api/forecasts`, `ScenarioPicker` and `ShockForm`, then the POST. Build this before the modal in 09.

Shortcuts allowed: Link and PDF modes can be preset-only at first (the trick PDF works through `preset=trick_pdf` with no upload UI). `LastRerunCost` can read from the last `ShockResult` kept in memory if `/api/runs` is not ready. Stub: presenter shortcuts.

## 11. Done when
- [ ] `/shock` shows three columns with no scrolling at 1440×900, and the title is readable from 4 metres on a projector.
- [ ] Rate hike is selected on load and the composer holds the RBI line.
- [ ] Clicking Fake fraud claim swaps the composer text. Clicking Trick PDF shows the file chip.
- [ ] Column 2 lists 7 numbered pending steps with the exact titles in section 7.
- [ ] Column 3 shows HDFCBANK 62, ICICIBANK 59, RELIANCE 58, TCS 47, each with a dot grid whose filled count matches the number.
- [ ] One click on "Check & re-think" moves to `/shock/shk_…` in under half a second and step 1 ticks.
- [ ] A second click while it runs does not start a second check.
- [ ] After the rate-hike run finishes, coming back to `/shock` shows "23 calls · ₹9.40 · 38 s" in the cost box and HDFCBANK 54 with "was 62".
- [ ] With the API stopped, the button is disabled and the pill says offline.
- [ ] The guardrail line is visible under the chances.

## 12. Demo line
"This is the live test. Pick one of your three scenarios or paste your own. The same seven steps run every time, and as it says here, nothing changes until it's confirmed."
