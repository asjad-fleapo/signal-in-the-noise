# 18-explain-hi: Explain simply (Hindi, voice playing)
Frame: screens/18-explain-hi.html · Route: `/explain/HDFCBANK` with language `hi` · Size: 1440×900

## 1. Purpose
- User need: many first-time investors read and listen more easily in Hindi. This is the same card as 17-explain-en in everyday Hindi, read aloud by a Hindi voice, with the sentence being spoken highlighted so the listener can follow along.
- Requirement served: 7 (explain simply: Hindi toggle and voice, the bonus item). Also 3 (the chance as "100 में 62") and 8 (the learning line and guardrail, in Hindi, shown and spoken).
- Scoring it moves: explainability and UX (15%). On stage this is the moment the product speaks to its real audience. The "हिंदी जाँची गई" badge shows the Hindi was checked by back-translation, which supports citation faithfulness (20%): the Hindi card carries the same numbers as the English one.
- This spec covers what is different from 17: the Hindi copy, and the voice player in its playing state. Layout and data are shared with 17-explain-en.

## 2. Entry and exit
Arrive from:
- 17-explain-en, top bar "हिं" (same route, language switches in place).
- 04-research-verdict, "हिंदी में".
- 01-onboarding, if Hindi was picked there, every later visit to Explain opens in Hindi.
- Any frame, top bar "हिं" then sidebar "आसान भाषा में".

Leave to: the same targets as 17-explain-en ("रसीदें देखिए" → 03-research-team, "पूरी बहस देखिए" → 03-research-team at the chat, a receipt chip → 05-receipt-sheet, a stock chip → that stock's card). Leaving the page, changing stock, or switching language stops the voice first.

## 3. Layout and components
Same regions, sizes and components as 17-explain-en section 3 (`StockPicker`, `ExplainCard`, `VoicePlayer`, `ChanceDots`, `GlossaryChips` in `apps/web/src/components/explain/`). Differences in this frame:

1. Document language: `useLang()` sets `<html lang="hi">` and `body[data-lang="hi"]`. The shell (sidebar, top bar, footer) switches by itself.
2. Font: all page copy uses the Devanagari face (`.deva`, `--font-deva`). Card text is 22.5px with 37px line height (Devanagari needs more leading than Latin). Latin words (HDFC, RBI, AI, NIFTY) and digits stay in Latin script.
3. Meta row: the badge "हिंदी जाँची गई" (`SupportBadge` style `.cs-ok` with a tick) when `Explain.reviewed` is true.
4. `ExplainCard` with `activeSentence = 3` (the fourth sentence). The active sentence is wrapped in `<mark class="hl" aria-current="true">`. The block label of that sentence shows a small amber pill with a speaker icon: "अभी यही वाक्य बोला जा रहा है".
5. `VoicePlayer` with `status="playing"`: indigo-tinted panel, the button shows a pause icon and "रोकें", status "बोल रहा है · वाक्य 4 / 8" with three moving dots, time "0:17 / 0:42", the track filled to 40% with a round knob, voice label "हिंदी आवाज़ (hi-IN)", speed "गति 0.9×".
6. Receipt chips, glossary and the dot card are in Hindi. The BACKTEST tag text stays "BACKTEST".

## 4. Data
Same calls as 17-explain-en section 4, with `lang=hi`:
- `GET /api/explain/HDFCBANK?lang=hi` (§20) → `Explain` with `lang: "hi"`, `speech_lang: "hi-IN"`, Hindi `paragraphs`, `opposite_line`, `glossary`, `speech_text`, and `reviewed`.
- `GET /api/research/HDFCBANK` (§7) for the price line, band, `calibration_note` and receipts. `Receipt.plain.hi` is used in the receipt sheet. Chip text is localised on the client from `Source.kind` and page ("Q2 नतीजे, पृ.4"), falling back to `Receipt.chip`.
- `202 { code: "explain_pending" }`: Hindi is not ready. See section 6.

Extra mapping in this frame:
- `Explain.reviewed` → the "हिंदी जाँची गई" badge, or the "not yet double-checked" note.
- `Explain.speech_text` → split into sentences, one utterance each. `speech_lang` → voice selection.
- Static strings come from `i18n/hi.ts`. Numbers use `Intl.NumberFormat("en-IN")` (Latin digits). Dates use short Hindi month names ("9 दिसं 2026").

## 5. Logic
Shared rules: logic/explain-i18n-voice.md §2 (Hindi generation and the back-translation check), §5 (language switching), §6 (speech text), §7 (voice). Everything below lives in `apps/web/src/hooks/useSpeech.ts` and `components/explain/VoicePlayer.tsx`.

Voice selection:
1. `const synth = window.speechSynthesis`. If it is undefined, status is `unavailable`.
2. Voices arrive late. Read `synth.getVoices()` on mount and again on the `voiceschanged` event. Wait at most 2 s before deciding there is no voice.
3. For `hi-IN`: normalise each voice's `lang` (`_` to `-`). Take the first voice with `lang === "hi-IN"`. If none, the first whose `lang` starts with `hi`. If none, there is no Hindi voice. Prefer a `localService` voice over a network voice when both exist, since it works offline.
4. For `en-IN` (used by the fallback and by 17): `en-IN`, then `en-GB`, then `en-US`, then any `en`.
5. The player label is built from the chosen voice: "हिंदी आवाज़ (hi-IN)". It shows the real `lang` tag so the presenter can see which voice is in use.

Fallback when no hi-IN voice exists:
6. Never send Devanagari text to an English voice. It produces noise or silence.
7. Keep the Hindi text on screen. The player shows: "इस डिवाइस पर हिंदी आवाज़ नहीं है।" and one button "अंग्रेज़ी में सुनिए". Pressing it plays `speech_text` of the English card (already cached, see 17 section 4) with the English voice. The highlight then follows by sentence index on the Hindi card when both cards have the same sentence count, otherwise by block (business, risk, chance).
8. If there is no English voice either, status is `unavailable` and the text reads "इस ब्राउज़र में आवाज़ उपलब्ध नहीं है।"
9. Before judging, check the demo laptop: Chrome desktop ships a Hindi network voice ("Google हिन्दी"), which needs internet.

Sentence-by-sentence playback and highlighting:
10. Split `speech_text` with `/(?<=[.?!।])\s+/` into `spoken[]`. Split the displayed blocks the same way into `shown[]` (paragraphs, `opposite_line`, learning line). `spoken` has two more sentences at the end: the short spoken guardrail. In this frame `shown.length = 6` and `spoken.length = 8`.
11. Mapping: `spoken[i]` highlights `shown[i]` for `i < shown.length`. The last two highlight the `GuardrailLine` next to the links. If `spoken.length − shown.length` is not 2, do not guess: highlight by block instead (sentence index divided across the three blocks by their sentence counts) or not at all.
12. On Listen: `synth.cancel()`, then create one `SpeechSynthesisUtterance` per sentence with `lang = speech_lang`, `voice`, `rate` (0.9 by default), `pitch = 1`, and queue them all with `synth.speak()`.
13. `utterance.onstart` → `activeSentence = i`, status text "बोल रहा है · वाक्य {i+1} / {n}". `onend` of the last one → status `idle`, `activeSentence = null`, progress 0. `onerror` (except `interrupted` and `canceled`) → stop and toast "आवाज़ रुक गई। फिर कोशिश कीजिए।"
14. Why one utterance per sentence: `onboundary` does not fire for most network voices, including Chrome's Hindi voice, and one long utterance can stop after about 15 s in Chrome. Per-sentence utterances fix both and give the highlight for free.
15. Progress: `progress = (chars in finished sentences + chars of the current sentence × fraction) / total chars`, where the fraction advances on a 100 ms timer using the estimate below. In the frame, sentence 4 of 8 has started, about 40% of the characters are done.
16. Time: `totalSec = round(speech_text.length / (cps × rate))` with `cps = 11.5` for Hindi (16 for English). `elapsedSec` is a wall-clock timer that pauses with the voice. These are estimates. Shortcut: drop the clock and show only "वाक्य 4 / 8".
17. Pause and resume: `synth.pause()` and `synth.resume()`. On Android Chrome `pause()` is unreliable, so if `synth.paused` is still false 250 ms after pausing, call `cancel()`, remember `activeSentence`, and on resume re-queue from that sentence.
18. Speed change while playing: `cancel()`, then re-queue from the current sentence at the new rate.
19. Always `cancel()` on: language switch, stock change, route change, unmount, and `visibilitychange` to hidden.
20. The highlight scrolls into view only if the card ever scrolls (it does not on the projector layout).

Hindi text:
21. `opposite_line` is built by code from `p_yes` ("…संभावना 100 में 62 है, यानी 100 में 38 बार ऐसा नहीं भी हो सकता।"), so the Hindi numbers cannot differ from the English ones.
22. `reviewed` is true only if the back-translation check passed. The frame's text is the brief's Hindi, seeded and read by a Hindi speaker.

## 6. States
- Playing (this frame): as described in section 3.
- Idle: same as 17 with Hindi labels. Button "सुनिए" with the play icon, status "अभी नहीं चल रहा", "0:00 / 0:42".
- Paused: button "फिर चलाइए" with the play icon, status "रुका हुआ · वाक्य 4 / 8", the highlight stays on the sentence, the dots stop moving.
- Finished: back to idle. No highlight.
- Voices loading: spinner on the button for up to 2 s.
- No Hindi voice: message and "अंग्रेज़ी में सुनिए" button (section 5, steps 6 to 8). The card text is unchanged.
- No speech support at all: "इस ब्राउज़र में आवाज़ उपलब्ध नहीं है।" and no button.
- Hindi not ready (`202 explain_pending`): show the English card with a note at the top "हिंदी आ रही है… अभी अंग्रेज़ी में दिखा रहे हैं।" Poll every 3 s, up to 10 times, then swap in the Hindi card. The player uses the English voice until then.
- Hindi not reviewed (`reviewed: false`): the badge is replaced by a grey note "हिंदी अभी दोबारा जाँची नहीं गई". The text still shows.
- Voice error mid-way: toast, status idle, the highlight clears.
- Loading, error, unknown ticker, new version after a shock: as in 17-explain-en section 6, with Hindi strings.

## 7. Interactions and copy
| Control | Action | HI | EN |
|---|---|---|---|
| Play button, idle | start from sentence 1 | सुनिए | Listen |
| Play button, playing | pause | रोकें | Pause |
| Play button, paused | resume from the same sentence | फिर चलाइए | Resume |
| Track | none in this build (not seekable) | | |
| Speed | cycle 0.8× → 0.9× → 1.0×, restart the current sentence | गति 0.9× | Speed 0.9× |
| Fallback button | play the English audio | अंग्रेज़ी में सुनिए | Listen in English |
| Stock chip | stop the voice, open that stock | HDFC बैंक 62 | HDFC Bank 62 |
| Links | stop the voice, go to research | रसीदें देखिए · पूरी बहस देखिए | See the receipts · See the full debate |
| EN (top bar) | stop the voice, switch to English | EN | EN |

Key strings (HI):
- Eyebrow "आसान भाषा में". Title "HDFC बैंक, सीधी-सादी भाषा में". Picker label "शेयर चुनिए". "सभी 40".
- Block labels: "कारोबार", "जोखिम", "संभावना", "रसीदें".
- Card text (from the brief): "HDFC बैंक को एक बड़ी पैसों की दुकान समझिए। हर लोन पर इसकी कमाई थोड़ी बढ़ी है, और कम लोग कर्ज़ चुकाने में चूक रहे हैं। यह अच्छी बात है।" · "जोखिम: अगर RBI ब्याज दरें बढ़ाता है, तो बैंक को जमा पर ज़्यादा ब्याज देना पड़ता है।" · "हमारी AI टीम के अनुसार अगले 4 हफ़्तों में इसके बाज़ार से बेहतर करने की संभावना 100 में 62 है, यानी 100 में 38 बार ऐसा नहीं भी हो सकता।" · "यह सीखने के लिए है, कोई टिप नहीं।"
- Player: "बोल रहा है · वाक्य 4 / 8", "हिंदी आवाज़ (hi-IN)", "अभी यही वाक्य बोला जा रहा है".
- Dots: "संभावना, 100 बिंदुओं में". "100 में, निफ्टी 50 से बेहतर". "100 में, ऐसा नहीं होता". "संभावित दायरा 55 से 68". "100 में 62 बार बेहतर · 100 में 38 बार नहीं". BACKTEST line: "जब हमने 60–65 कहा, तब 100 में 58 बार ऐसा हुआ (n=212)। लाइव अनुमानों का नतीजा 6 जन 2027 से आएगा।"
- Glossary: title "ये शब्द सुनेंगे". "नेट इंटरेस्ट मार्जिन: बैंक लोन पर जो कमाता है और जमा पर जो देता है, उसका फ़र्क़।" "NPA: ऐसे कर्ज़ जो लौटाए नहीं जा रहे।" "निफ्टी को हराना: भारत की 50 बड़ी कंपनियों के सूचकांक से बेहतर करना।"
- Badge "हिंदी जाँची गई". Guardrail: "हम सिखाते हैं, टिप नहीं देते। यह सीखने के लिए है, निवेश सलाह नहीं। SEBI-पंजीकृत नहीं। सिर्फ़ अभ्यास का पैसा।"

## 8. Guardrails
- Shown in Hindi: the learning line in the card, the `GuardrailLine` beside the links, and the shell footer. The BACKTEST tag stays on the calibration sentence.
- Spoken: `speech_text` ends with the short guardrail ("यह शिक्षा के लिए है, निवेश की सलाह नहीं। ये सिर्फ़ अभ्यास के सौदे हैं।"), and the guardrail line is highlighted while it is read.
- Hindi banned list (logic/guardrails.md): no "खरीदें", "बेचें", "पक्का मुनाफ़ा", "गारंटी", "ज़रूर बढ़ेगा", no imperative telling the reader what to do. "टिप" appears only in "टिप नहीं".
- The opposite chance ("100 में 38 बार ऐसा नहीं भी हो सकता") is always shown and always spoken.
- No auto-play. Audio starts only on a press.
- A Hindi card that failed the check is never labelled "जाँची गई".

## 9. Accessibility and projector
- Sizes: card text 22.5px Devanagari with 37px line height, dot numbers 52px and 30px, glossary meanings 15px with 22px line height.
- Never colour alone: the spoken sentence has the yellow highlight, `aria-current="true"`, and the pill with a speaker icon and words on its block label. The playing state has a pause icon, the word "रोकें", and the status text. The Hindi check is a tick plus words.
- Player status is `aria-live="polite"` and announces only the sentence number, not the sentence text, so a screen reader does not talk over the voice.
- The track is `role="progressbar"` with `aria-valuenow`. The button's `aria-label` follows its state ("रोकें", "सुनिए").
- Keyboard: Tab reaches the play button, speed, links and chips. `L` toggles play and pause. Escape stops and clears the highlight.
- `<html lang="hi">` is set so screen readers and the browser pick Devanagari shaping and the right reading voice.
- Reduced motion: the three status dots stop moving, the highlight still moves sentence by sentence.

## 10. Build notes
Web: the same files as 17-explain-en. The work specific to this frame is in `hooks/useSpeech.ts` and `components/explain/VoicePlayer.tsx`, plus `i18n/hi.ts`.

Suggested hook shape:
```ts
useSpeech(text: string, lang: "en-IN" | "hi-IN"): {
  status: "idle" | "loading" | "playing" | "paused" | "unavailable" | "no-voice";
  sentenceIndex: number | null; sentenceCount: number;
  progress: number; elapsedSec: number; totalSec: number;
  voiceLabel: string; rate: number;
  play(): void; pause(): void; resume(): void; stop(): void; setRate(r: number): void;
}
```
`TopBar` reads the same hook instance through a small context so its Listen button and the card's button stay in sync.

API: `agents/explainer.py` (Hindi call and back-translation check), `explain/speech.py` (Hindi normalisation: "एच डी एफ़ सी बैंक", "आर बी आई", "प्रतिशत"), `explain/glossary.py` (Hindi terms and meanings).

No contract additions beyond the one in 17 (`Explain.paragraph_receipts`).

Build order: 1) Hindi strings and the `.deva` text styles, 2) `useSpeech` with per-sentence utterances and `activeSentence`, 3) highlight spans in `ExplainCard`, 4) pause, resume and speed, 5) the no-voice fallback, 6) the `explain_pending` and `reviewed: false` states.

Shortcuts allowed: seed the HDFC Bank Hindi card from the brief. Hindi for the other 39 stocks can be generated on first request. The clock and the speed control are optional. Sentence highlight must ship. Server-side text to speech is out of scope.

Stub until ready: the Android pause workaround (desktop Chrome is the demo target), block-level highlight for the English-audio fallback.

## 11. Done when
- [ ] Pressing हिं on `/explain/HDFCBANK` switches the title, the card, the dots card, the glossary, the links and the shell to Hindi with no reload, and `<html lang>` becomes `hi`.
- [ ] The Hindi chance sentence shows 62 and 38, the same numbers as the English card.
- [ ] Pressing "सुनिए" in Chrome on the demo laptop plays a Hindi voice. The label shows "हिंदी आवाज़ (hi-IN)".
- [ ] While it plays, exactly one sentence is highlighted, and the highlight moves to the next sentence when the voice does. The status reads "वाक्य N / 8".
- [ ] The button shows a pause icon and "रोकें" while playing. Pressing it stops the sound within a moment and keeps the highlight. Pressing again resumes from the same sentence.
- [ ] The last thing spoken is the guardrail, and the guardrail line is highlighted while it is read. Then the player returns to idle.
- [ ] Switching to EN, picking another stock, or leaving the page stops the sound at once.
- [ ] With the Hindi voice removed (test in a browser that has none, for example Firefox on a machine without a Hindi voice), the player says there is no Hindi voice and offers "अंग्रेज़ी में सुनिए". Hindi text is never read by an English voice.
- [ ] With `reviewed: false` in the response, the "हिंदी जाँची गई" badge is replaced by the "not yet double-checked" note.
- [ ] No sound plays on page load.
- [ ] At 1440×900 nothing scrolls or overflows, and Devanagari glyphs are not clipped at the top or bottom of lines.

## 12. Demo line
"One tap and the same explanation is in Hindi, checked by translating it back. Press listen, and it reads it out in a Hindi voice, highlighting each sentence as it goes, and it always says both sides: 62 in 100 it does better, 38 in 100 it does not."
