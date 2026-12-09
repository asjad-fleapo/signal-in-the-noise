# 17-explain-en: Explain simply (English, voice idle)
Frame: screens/17-explain-en.html · Route: `/explain/HDFCBANK` (`/explain/:ticker`) · Size: 1440×900

## 1. Purpose
- User need: a first-time investor does not want a research report. They want four short paragraphs they could read to a parent: what the company is, what is going well, what could go wrong, and the chance both ways. Then the option to hear it.
- Requirement served: 7 (explain simply: plain language, Hindi toggle, voice). Also 3 (forecast as "62 in 100"), 4 (receipt chips under the factual paragraph) and 8 (the learning line and guardrail).
- Scoring it moves: explainability and UX (15%). The card is large enough to read from the back of a room, the opposite chance is always stated, and jargon is defined on the same screen. The receipt chips and the BACKTEST line keep it honest for citation faithfulness (20%) and calibration (20%): the simple version makes no claim the research page cannot back.
- This spec covers the English card with the voice player idle. The Hindi card with the player running is 18-explain-hi, which shares this layout.

## 2. Entry and exit
Arrive from:
- Sidebar "Explain" (any frame). With no ticker it opens the last viewed stock, or the top-ranked one.
- 04-research-verdict, "Explain simply" and "हिंदी में" (the second sets the language first).
- 02-home, a forecast row's "Explain" action.
- 12-shock-result-real, "Explain what changed" (opens the version 2 card).

Leave to:
- "See the receipts": `/research/HDFCBANK?tab=team` (03-research-team, "What our research found").
- "See the full debate": `/research/HDFCBANK?tab=team#debate` (03-research-team, the team chat).
- A receipt chip: `/research/HDFCBANK?tab=team&receipt=S1` (05-receipt-sheet).
- A stock chip: `/explain/:ticker` for that stock. "All 40" opens a searchable list (popover) of the universe.
- Top bar EN / हिं: same route, Hindi card (18-explain-hi).
- BACKTEST tag: `/report-card` (07-report-card).

## 3. Layout and components
Page file: `apps/web/src/pages/Explain.tsx`. Usable area 1160×768. Heights: header with picker 56, gap 14, body 698. Body is two columns: the card (714px) and a right column (430px) with a 16px gap.

1. Header (56). Eyebrow "Explain simply", `h1` "HDFC Bank, in plain words". Right: `StockPicker` (`src/components/explain/StockPicker.tsx`).
   - Props: `current: string`, `options: { ticker; name; p_yes }[]`, `onPick(ticker)`.
   - Five pills (name + chance) and an "All 40" pill with a search icon. The current stock is first, dark, `aria-pressed="true"`.
2. `ExplainCard` (`src/components/explain/ExplainCard.tsx`). One `.card`, 698px high.
   - Props: `explain: Explain`, `research: Research | null`, `activeSentence: number | null`, `lang: Lang`.
   - Meta row (12.5px): "HDFC Bank · Banking · ₹1,004.75 ▲ 0.3%" on the left, "Run #7 · forecast F-0281 v1 · 9 Dec 2026, 15:30" on the right.
   - Three labelled blocks, each a small label with a coloured dot and a word, then text at 23px with 34px line height:
     - "The business": `paragraphs[0]`, then a "RECEIPTS" line with `ReceiptChip`s (`src/components/ui/ReceiptChip.tsx`).
     - "The risk": `paragraphs[1]`.
     - "The chance": `opposite_line`, with "62 in 100" in indigo bold and the second half ("which also means a 38 in 100 chance it doesn't") in bold. Then the learning line "This is for learning, not a tip." in bold.
   - `VoicePlayer` (`src/components/explain/VoicePlayer.tsx`), 76px, pinned to the bottom of the card. Props: `status: "idle" | "loading" | "playing" | "paused" | "unavailable"`, `sentenceIndex`, `sentenceCount`, `progress: 0..1`, `elapsedSec`, `totalSec`, `rate`, `voiceLabel`, `onToggle()`, `onRate(next)`. Idle state as drawn: dark "Listen" button with a play icon, "Not playing yet", "0:00 / 0:38", empty track, "English (India) voice", "Speed 0.9×".
   - Links row (50): `.btn-sec` "See the receipts", `.btn-ghost` "See the full debate →", and a `GuardrailLine` on the right.
3. Right column.
   - `ChanceDots` (`src/components/explain/ChanceDots.tsx`, props `pYes`, `band: [number, number]`, `calibration: Research["calibration_note"]`, `resolvesOn`). Title "The chance, as 100 dots", `DotGrid` (`src/components/ui/DotGrid.tsx`, `n=62`, `size=19`, `gap=5`), beside it "62 out of 100, it beats the NIFTY 50", "38 out of 100, it doesn't", "Likely range 55 to 68". Under it the line "62 in 100 it does better · 38 in 100 it doesn't", then `BacktestTag` + "When we said 60–65, it happened 58 times in 100 (n=212). Live forecasts resolve from 6 Jan 2027."
   - `GlossaryChips` (`src/components/explain/GlossaryChips.tsx`, props `items: { term; meaning }[]`). Title "Words you might hear", then each term as a chip with its meaning under it at 15px. Up to 4 items.

Shell: `AppShell`, `Sidebar`, `TopBar`, `GuardrailFooter`. The top-bar Listen button triggers the same player as the card's button.

## 4. Data
| Call | When | Used for |
|---|---|---|
| `GET /api/explain/{ticker}?lang=en` (§20) → `Explain` | on load, on ticker change, on language change | paragraphs, opposite line, glossary, speech text |
| `GET /api/research/{ticker}` (§7) → `Research` | on load (shared cache with 03 and 04) | price line, band, `calibration_note`, receipt chips, forecast id and version |
| `GET /api/forecasts` (§6) | on load (shared cache with Home) | picker options |

Field to UI mapping:
- `Explain.paragraphs[0..1]` → "The business" and "The risk". A third paragraph, if present, gets the label "Also".
- `Explain.opposite_line` → "The chance". Built by code on the server, so it always matches `p_yes`.
- Learning line → from `i18n` (`explain.learning`), not from the API response body.
- `Explain.p_yes` → `DotGrid n`, the 62 and the 38 (`100 − p_yes`).
- `Explain.forecast_id`, `version` → meta row. `Research.forecast.committed_at` → date. `Research.run_id` → "Run #7".
- `Research.forecast.band` → "55 to 68". `Research.calibration_note` → the BACKTEST sentence (`bucket`, `happened_pct`, `n`).
- `Explain.glossary[]` → chips.
- `Explain.speech_text`, `speech_lang` → `useSpeech`. Not rendered as text.
- Receipt chips: `Explain.paragraph_receipts[i]` (contract addition) gives labels such as `["S1","S2"]`. Chip text comes from `Research.receipts[].chip`. If the field is missing, show the first two of `Research.verdict.receipts` under the first paragraph.

Caching: `Explain` is fixed per `(forecast_id, version, lang)`. Cache it in memory by that key. Fetch both languages on first load so the toggle is instant.

## 5. Logic
Shared rules: logic/explain-i18n-voice.md (text rules §1, code-built lines §2, glossary §3, speech text §6, voice §7).

1. Which ticker: `:ticker` from the route. `/explain` with no ticker redirects to `localStorage["sitn.lastTicker"]`, else to the first row of `/api/forecasts`.
2. Picker options: the current stock, then the top 4 other stocks by `p_yes`, except that the most recently viewed other stock replaces the fourth. In the frame that is why TCS (47) appears after three high-ranked names.
3. Version safety: if `Explain.version` differs from `Research.forecast.version`, refetch both. Never show a card for an old number (after a shock, HDFC Bank must read 54, not 62).
4. Opposite chance: always rendered, same size as the chance, in the same sentence. `38 = 100 − p_yes`. Do not compute it from text.
5. Emphasis inside `opposite_line`: wrap the first match of `/\d+ in 100/` in the indigo bold span, and bold everything from "which also means" (EN) or "यानी" (HI) to the end. If neither pattern matches, render the line plain.
6. Sentences for the voice highlight: split each displayed block with `/(?<=[.?!।])\s+/`. Order: paragraphs, `opposite_line`, learning line. Each sentence is a `<span data-s={i}>`. In this frame `activeSentence` is null, so nothing is highlighted.
7. Voice, idle state:
   - On mount, `useSpeech` loads voices (`getVoices()` and the `voiceschanged` event) and picks one for `speech_lang` with the order `en-IN`, `en-GB`, `en-US`, any `en`. The label shows the picked voice's language in words: "English (India) voice", "English (UK) voice".
   - Nothing plays until the user presses Listen. No auto-play.
   - Total time is an estimate, since the Web Speech API reports no duration: `totalSec = round(speech_text.length / (16 × rate))` for English. It is corrected to the real elapsed time when playback ends.
   - Speed button cycles 0.8× → 0.9× → 1.0× → 0.8×. Default 0.9×, stored in `localStorage["sitn.rate"]`. Open point for the lead: logic/explain-i18n-voice.md §7 uses 0.95 and steps 0.8 / 0.95 / 1.1. The frame was briefed with 0.9. Keep one constant `DEFAULT_RATE` in `useSpeech.ts` and let the label print it.
   - Pressing Listen moves to the playing state, specified in 18-explain-hi section 5.
8. Dot grid: 10 × 10, filled left to right, top to bottom, `p_yes` dots filled. No animation needed.

## 6. States
- Loading: skeleton lines in the card (three blocks), skeleton dot grid, picker visible. Listen disabled.
- `Explain` missing because the run has not reached this stock: `StateCard` "This stock has not been explained yet. The team is still working on it." with a link to Home.
- Unknown ticker (404 `unknown_ticker`): `StateCard` "We only cover 40 large NSE stocks." with the picker.
- Error: `StateCard` "We could not load the plain-language card. Try again." The right column still renders from `Research` if that call succeeded.
- `Research` failed but `Explain` loaded: card renders, receipt chips and the band are hidden, the BACKTEST line is hidden. The dot grid still works from `Explain.p_yes`.
- Voice unavailable (`window.speechSynthesis` missing): the player shows "Voice is not available in this browser." and no Listen button. The top-bar Listen is hidden too.
- Voices still loading: Listen shows a spinner for at most 2 s, then either enables or goes to unavailable.
- No `en-IN` voice: fall through to `en-GB`, then `en-US`, without a message. The label names the voice actually used.
- New version after a shock: the first sentence is the code-built update line ("Update at 15:42: the chance moved from 62 to 54 in 100 after the RBI raised rates."), the meta row shows "v2", and the dot grid uses `data-was` to ring the lost dots.
- Long text: the card has room for about 12 lines at 23px. If the text is longer, drop the font to 21px. Never scroll inside the card on the projector layout.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Stock chip | open that stock's card | HDFC Bank 62 | HDFC बैंक 62 |
| All chip | searchable list of the 40 stocks | All 40 | सभी 40 |
| Listen | start reading (see 18) | Listen | सुनिए |
| Speed | cycle the rate | Speed 0.9× | गति 0.9× |
| Receipts link | go to research findings | See the receipts | रसीदें देखिए |
| Debate link | go to the team chat | See the full debate | पूरी बहस देखिए |
| Receipt chip | open the receipt | Q2 results, p.4 | Q2 नतीजे, पृ.4 |
| EN / हिं (top bar) | switch language | EN · हिं | EN · हिं |

Key strings:
- Eyebrow "Explain simply" / "आसान भाषा में". Title "{name}, in plain words" / "{name}, सीधी-सादी भाषा में".
- Block labels: "The business" / "कारोबार". "The risk" / "जोखिम". "The chance" / "संभावना". "Receipts" / "रसीदें".
- Card text (EN, from the brief): "Think of HDFC Bank as a big money shop. It's earning a bit more on every loan, and fewer people are failing to repay. That's good." · "The risk: if RBI raises interest rates, the bank pays more on deposits before it can charge more on loans." · "Our AI team thinks there's a 62 in 100 chance it does better than the overall market over the next 4 weeks, which also means a 38 in 100 chance it doesn't." · "This is for learning, not a tip."
- Player: "Not playing yet" / "अभी नहीं चल रहा". "English (India) voice" / "हिंदी आवाज़ (hi-IN)".
- Dots: "The chance, as 100 dots" / "संभावना, 100 बिंदुओं में". "62 in 100 it does better · 38 in 100 it doesn't" / "100 में 62 बार बेहतर · 100 में 38 बार नहीं". "Likely range 55 to 68" / "संभावित दायरा 55 से 68".
- Glossary title "Words you might hear" / "ये शब्द सुनेंगे". Net interest margin: "What the bank earns on loans minus what it pays on deposits." NPA: "Loans not being repaid." Beat the Nifty: "Do better than India's top-50 index."

## 8. Guardrails
- Shown: the learning line inside the card, the `GuardrailLine` beside the links ("We teach, we don't tip. Education, not investment advice. Not SEBI-registered. Practice money only."), the BACKTEST tag on the calibration sentence, and the shell footer.
- The card text passes the banned-phrase filter on the server (logic/guardrails.md). The page adds nothing that tells the reader what to do: no "good pick", "worth adding", "buy", "sell", "hold".
- The chance is never shown without the opposite chance. It is never called a prediction that will happen, and never given as a return.
- The spoken text ends with the short guardrail, so the audio alone is also compliant.
- There is no "Add to practice portfolio" action on this screen. That stays on 04-research-verdict, next to the full reasoning.

## 9. Accessibility and projector
- Sizes: card text 23px (well above the 18px floor), dot numbers 52px and 30px, labels 12 to 15px, glossary meanings 15px.
- Never colour alone: the three block labels are words (the dot is decoration). The dot grid has an `aria-label` ("62 of 100 dots filled: 62 in 100 it does better, 38 in 100 it doesn't") and the same sentence in text under it.
- The card is an `<article>`. The glossary is a `<dl>`. Picker pills are buttons with `aria-pressed`.
- Player: a `role="group"` with an `aria-live="polite"` status. Listen is a real button, reachable by Tab, activated by Enter or Space. Speed has an `aria-label` ("Speed 0.9 times, press to change").
- Keyboard: `L` toggles Listen when focus is not in a field (also shown in the button's title).
- Contrast: body text is ink on white. The grey "38" uses the `wait` token at 30px bold (large text).
- Nothing animates in the idle state.

## 10. Build notes
Web, create: `pages/Explain.tsx`, `components/explain/{StockPicker,ExplainCard,VoicePlayer,ChanceDots,GlossaryChips}.tsx`, `hooks/useSpeech.ts`. Reuse `ui/{DotGrid,ReceiptChip,BacktestTag,GuardrailLine,StateCard,Skeleton}.tsx`. Routes `/explain` and `/explain/:ticker` in `src/main.tsx`. Strings under `explain.*` in `i18n/{en,hi}.ts`.

API, create: `routers/explain.py`, `agents/explainer.py`, `explain/{glossary,speech}.py`.

Contract additions used by this frame:
- `Explain.paragraph_receipts?: string[][]`, receipt labels per paragraph (the Explainer already produces `paragraph_claim_ids`, so this is a lookup on the server).

Build order: 1) static card from a fixture of `Explain`, 2) dot grid and glossary, 3) API wiring and both-language cache, 4) `useSpeech` idle state and voice label, 5) playing state (18), 6) picker and states.

Shortcuts allowed: seed the HDFC Bank card from the brief text. The picker can be a plain list of the top 5 with no search. Speed control can be dropped (fixed rate) if time is short. Receipt chips can come from `Research.verdict.receipts`.

Stub until ready: "All 40" popover, the `L` shortcut.

## 11. Done when
- [ ] `/explain/HDFCBANK` loads with "Explain" active in the sidebar and the HDFC Bank pill pressed.
- [ ] The card shows the business, the risk and the chance as three labelled blocks at 18px or larger, then the learning line.
- [ ] The chance sentence states both numbers, and they add up to 100. Changing `p_yes` in the database changes both the sentence and the dot grid after a refresh.
- [ ] The dot grid has exactly `p_yes` filled dots, with the line "62 in 100 it does better · 38 in 100 it doesn't" under it.
- [ ] The calibration sentence carries the BACKTEST tag.
- [ ] Three glossary terms show with their meanings.
- [ ] The player is idle on load. No sound plays until Listen is pressed. The voice label names an English voice.
- [ ] "See the receipts" and "See the full debate" open the research page for the same stock. A receipt chip opens its receipt.
- [ ] Picking another stock changes the URL, the title, the card and the dots.
- [ ] The top-bar हिं toggle switches to the Hindi card without a reload.
- [ ] After a Market Shock on this stock, the card shows the new number and "v2", never the old text.
- [ ] No "buy", "sell", "hold" or "you should" appears. At 1440×900 nothing scrolls or overflows.

## 12. Demo line
"This is the same HDFC Bank research in words a first-time investor would use: a money shop, what is going well, what could go wrong, and 62 in 100, which also means 38 in 100 it does not. Every hard word is explained on the right, and the receipts are one tap away."
