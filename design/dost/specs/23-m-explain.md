# 23-m-explain: Explain card on a phone, English (later pass)

Frame: screens/23-m-explain.html · Route: `/explain/:ticker` at widths under 768px · Size: 390×844

## 1. Purpose
The phone version of the plain-language card. One stock, explained like a friend would, with a Listen button, simple meanings for hard words, and a language switch.

- Requirements shown: 7 explain simply (plain language, Hindi, voice), 3 forecast, 8 guardrails.
- Scoring: explainability and UX (15%). This is the screen most likely to be shared from a phone.
- Status: later pass. Desktop frames 17-explain-en and 18-explain-hi are the build target.

## 2. Entry and exit
- Arrive: the Explain tab (last ticker, default HDFCBANK), or "Listen" on 22-m-research.
- Stock name with the down arrow → bottom sheet with the 40 stocks, ranked. Picking one loads its card.
- "English | हिंदी" → same card in the other language (phone form of 18-explain-hi).
- "Listen" → plays the card. The button becomes Pause with a progress bar.
- A jargon chip → shows its meaning under the chips. One open at a time.
- Other tabs as on 21-m-home.

## 3. Layout and components
Logic owner: `specs/17-explain-en.md` (card, glossary, Listen) and `specs/18-explain-hi.md` (Hindi, playing state). Shared rules: `logic/explain-i18n-voice.md`.

| Region | Height | Component | Change from desktop |
|---|---|---|---|
| Status area | 52 | `MobileShell` header | Eyebrow "Explain it simply", stock picker, language toggle with full words (English, हिंदी). The toggle sits here, not in a top bar. |
| Explain card | about 440 | `explain/ExplainCard.tsx` with `compact` | Small `DotGrid` (6px dots, 2px gaps, 78px square) beside "62 out of 100". Text is 14.5px on 22px lines. |
| Listen | 48, in card | `explain/ListenButton.tsx` | Full-width button at the bottom of the card. No separate player panel: progress shows inside the button. |
| Jargon | about 116 | `explain/GlossaryChips.tsx` | One row of chips and one meaning box. Desktop shows all meanings at once. |
| Guardrail line | 32 | `ui/GuardrailLine` | Under the glossary. |
| Strip and tabs | 30 + 64 | `GuardrailFooter short`, `TabBar` | Explain tab active. |

The stock picker is a bottom sheet (`ui/Sheet.tsx side="bottom"`). Desktop uses a side list.

## 4. Data
One call: GET `/api/explain/{ticker}?lang=en|hi` (`api-contract.md` #20).
- `p_yes` → 62 and `DotGrid n`. `paragraphs[]` → the three paragraphs. `opposite_line` is already inside the last paragraph and must be present.
- `glossary[]` → chips (`term`) and the meaning box (`meaning`).
- `speech_text`, `speech_lang` → `useSpeech`. Estimated time for the button = words ÷ 2.6, rounded to 5 s ("Listen · 35 s").
- `202 explain_pending` for Hindi → keep English and show "Hindi is on its way."
- The picker list uses GET `/api/forecasts` (already cached from Home).

## 5. Logic
No new logic. Phone-only rules:
1. The language toggle here sets the same `useLang` value as the desktop top bar. It is stored in `localStorage` and applies to every tab.
2. The first glossary chip is open by default so the meaning box is never empty.
3. If the text is longer than the first viewport, the card grows and the page scrolls. The Listen button then sticks to the bottom of the viewport above the guardrail strip.
4. Speech stops when the user changes tab, stock or language.

## 6. States
As in `specs/20-states.md`, row "17 Explain". Phone forms: loading shows three skeleton lines and a disabled Listen button. No voice for the language on this device → the button reads "Voice not available on this phone" and is disabled, and the text stays.

## 7. Interactions and copy
| Control | EN | HI |
|---|---|---|
| Eyebrow | "Explain it simply" | "आसान भाषा में" |
| Toggle | "English" · "हिंदी" | same |
| Number | "62 out of 100" · "chance it beats NIFTY 50 by 6 Jan 2027" | "100 में से 62" · "संभावना कि यह 6 जन 2027 तक NIFTY 50 से बेहतर करे" |
| Listen | "Listen · 35 s" → "Pause" | "सुनिए · 35 से" → "रोकें" |
| Glossary title | "Words made simple" | "मुश्किल शब्द, आसान मतलब" |
| Chips | "Net interest margin" · "NPA" · "Beat the Nifty" | "नेट इंटरेस्ट मार्जिन" · "NPA" · "Nifty से बेहतर" |
| Meaning (open chip) | "Net interest margin = what the bank earns on loans minus what it pays on deposits." | "नेट इंटरेस्ट मार्जिन = बैंक लोन पर जो कमाता है, उसमें से जमा पर जो देता है वह घटाकर।" |

Card text is exactly the EN and HI text in `design/BRIEF.md`, split into three paragraphs. It comes from the API, not from the i18n files.

## 8. Guardrails
- The card must state the opposite chance ("a 38 in 100 chance it doesn’t") and end with "This is for learning, not a tip." If `opposite_line` is missing, do not render the card: show the error state.
- `GuardrailLine` under the glossary: "A chance, not a promise. Education, not investment advice. Not a SEBI-registered adviser."
- The spoken text ends with the same guardrail sentence.
- Fixed strip above the tab bar as on every phone screen.

## 9. Accessibility and projector
- Not shown on the projector. Reading text is 14.5px with 22px lines. The number is 40px.
- Hindi uses Noto Sans Devanagari at 15px with 25px lines. Check that the card still fits or scrolls cleanly.
- Chips are 32px high buttons with `aria-expanded`. The meaning box is `aria-live="polite"`.
- The Listen button has `aria-pressed` while playing. Screen reader users can read the same text directly, so speech never auto-plays.

## 10. Build notes
- Reuse `pages/Explain.tsx`. Under 768px pass `compact` to `ExplainCard` and render `GlossaryChips` in `mode="single"`.
- `hooks/useSpeech.ts` is shared with desktop. Nothing phone-specific except stopping on tab change.
- Build after 17 and 18 work on desktop. API: nothing new.

## 11. Done when
- [ ] At 390×844 the card, Listen button, chips, one meaning and the guardrail line show with no clipping in English.
- [ ] Switching to हिंदी shows the Hindi text and the page scrolls if it is longer.
- [ ] Listen speaks the card in an en-IN voice, and in a hi-IN voice after switching. Pause works.
- [ ] Tapping "NPA" swaps the meaning box.
- [ ] The Explain tab is marked active and the strip stays above the tab bar.

## 12. Demo line
"One tap and the phone reads it out, in English or Hindi, and it always says the other side: 38 times in 100, it doesn't."
