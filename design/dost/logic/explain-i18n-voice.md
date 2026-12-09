# Explain, Hindi and voice

Summary: every forecast version gets a plain-language card in English and Hindi, written by the Explainer agent under fixed rules (about class-8 reading level, one analogy, always state the opposite chance, never an imperative). Hindi is checked by back-translation before it is marked reviewed. Voice uses the browser's Web Speech API with en-IN and hi-IN voices, one utterance per sentence so the current sentence can be highlighted. The market mood line is a rule on India VIX and the NIFTY day change, with no LLM.
This is the explainability and UX criterion (15%). The opposite-chance line and the no-imperative rule also serve the guardrails requirement.

## Files

- `apps/api/agents/explainer.py`: prompts, schema, back-translation check, `speech_text` builder.
- `apps/api/explain/{glossary,speech,mood}.py` (new): static glossary, text normalisation for TTS, mood rule.
- `apps/api/routers/{explain,market}.py`: `GET /api/explain/{ticker}?lang=`, `GET /api/market`.
- `apps/api/guardrails/copy_rules.py`: post-filter on all Explainer output (guardrails.md).
- Web: `pages/Explain.tsx`, `hooks/{useLang,useSpeech}.ts`, `i18n/{en,hi}.ts`, `components/explain/{ExplainCard,GlossaryChips,VoicePlayer}.tsx`, `components/shell/TopBar.tsx` (language toggle, Listen).

## 1. Plain-language rules (the Explainer contract)

| # | Rule | Check in code after generation |
|---|---|---|
| 1 | Short sentences, common words. Target: a class-8 student can read it aloud | average sentence length ≤ 16 words, no sentence over 24 words, at most 5% of words longer than 3 syllables (EN). For HI: average ≤ 18 words per sentence |
| 2 | Exactly one everyday analogy, in the first paragraph | not checked by code, in the prompt |
| 3 | Say the chance as "N in 100", never "N%" in running text | regex: no `\d+\s?%` in paragraphs except inside quoted source numbers |
| 4 | Always state the opposite chance right after the chance | `opposite_line` must contain `100 − p_yes` |
| 5 | Never an imperative and never advice: no buy, sell, hold, invest, "you should" | banned-phrase filter (guardrails.md) |
| 6 | One good thing, one risk, in that order, each traceable to a published claim | each paragraph maps to `claim_ids` in the output |
| 7 | No new facts or numbers. Only numbers present in the verdict, the cited claims, the probability and the horizon | every number in the text must be in the allowed set |
| 8 | Jargon is either avoided or is a glossary term | any term from the jargon list that appears must be in `glossary` |
| 9 | End with the learning line: "This is for learning, not a tip." / "यह सीखने के लिए है, कोई टिप नहीं।" | appended by code, not by the model |
| 10 | 3 to 5 sentences per paragraph, 2 or 3 paragraphs, at most 110 words in total | length check |

A failed check triggers one regeneration with the failure named. A second failure falls back to a template built from the verdict:
"{name}: our AI team sees {for_point_1}. The risk: {against_point_1}. They think there is a {p} in 100 chance it does better than the overall market over the next 4 weeks."

## 2. Explainer calls

Three cheap-tier calls per forecast version, cached by `(forecast_id, version, lang)` in a row of the `research` JSON (and by `llm_cache`).

Call 1, English. Input: `Verdict`, the published claims it cites, receipts' quotes, `p_yes`, band, the glossary term list. Output:

```python
class ExplainOut(BaseModel):
    paragraphs: list[str]                 # 2 or 3
    paragraph_claim_ids: list[list[str]]  # same length as paragraphs
    analogy: str                          # the analogy phrase used, for logging
    glossary_terms: list[str]             # keys from the static glossary that the reader may need, at most 4
    receipt_plain: dict[str, str]         # {"S1": "the bank earns a little more on each loan than it did 3 months ago."}
```

Prompt outline: the rules above as a numbered list, two good examples (the HDFC Bank text from the brief is one), one bad example with the reason ("says 'a good buy': that is advice"), then the data.

Call 2, Hindi. Input: the checked English paragraphs plus the glossary in Hindi. Instructions: "Write this in everyday Hindi as spoken in north India, in Devanagari. Do not translate word for word. Keep company names, RBI, NIFTY and numerals in Latin script. Use simple words: 'जोखिम', 'कमाई', 'कर्ज़', 'ब्याज दर', 'बाज़ार'. Use the respectful 'आप' form. Do not add or remove facts. Say chances as '100 में 62'." Output: `paragraphs`, `receipt_plain`.

Call 3, back-translation check. Input: only the Hindi paragraphs (not the English). Output:

```python
class BackOut(BaseModel):
    english: list[str]                    # literal back-translation, one per paragraph
    numbers: list[str]                    # every number found in the Hindi text
    advice_like: bool                     # does any sentence tell the reader what to do?
```

`reviewed = True` only if all hold:
1. The multiset of numbers in the Hindi text equals the multiset in the English paragraphs (Devanagari digits mapped to Latin first).
2. `advice_like` is false and the Hindi banned list has no hit.
3. Each back-translated paragraph shares at least 55% of content-word stems with its English source (lower-cased, stop words removed, simple suffix stripping), or at least 3 of its key terms (company, the for-point noun, the risk noun, "100").
4. Company name and `p_yes` appear.

If the check fails: regenerate Hindi once. If it fails again, serve the Hindi text with `reviewed: false` and the UI shows a small "Hindi not yet double-checked" note. While Hindi is not generated at all, `GET /api/explain/{ticker}?lang=hi` returns 202 `explain_pending` and the client shows the English card with "Hindi is on its way".

Code-built fields (never from the model):
- `opposite_line` EN: "Our AI team thinks there's a {p} in 100 chance it does better than the overall market over the next 4 weeks, which also means a {100−p} in 100 chance it doesn't." HI: "हमारी AI टीम के अनुसार अगले 4 हफ़्तों में इसके बाज़ार से बेहतर करने की संभावना 100 में {p} है, यानी 100 में {100−p} बार ऐसा नहीं भी हो सकता।"
- The learning line (rule 9) and the guardrail sentence.
- After a shock, version 2 gets a new card. The first sentence is built by code: "Update at 15:42: the chance moved from 62 to 54 in 100 after the RBI raised rates."

## 3. Glossary (`explain/glossary.py`, static, reviewed by a human)

A dict of about 30 entries `{key, term: {en, hi}, meaning: {en, hi}, match: [regex]}`. Required entries:

| Term | Meaning (EN) | Meaning (HI) |
|---|---|---|
| Net interest margin | what the bank earns on loans minus what it pays on deposits | बैंक लोन पर जो कमाता है और जमा पर जो देता है, उसका फ़र्क़ |
| NPA | loans not being repaid | ऐसे कर्ज़ जो लौटाए नहीं जा रहे |
| Beat the Nifty | do better than India's top-50 index | भारत की 50 बड़ी कंपनियों के सूचकांक से बेहतर करना |
| Repo rate | the rate at which RBI lends to banks | वह दर जिस पर RBI बैंकों को पैसा देता है |
| Basis point | one hundredth of one percent | एक प्रतिशत का सौवां हिस्सा |
| Drawdown | how far the portfolio has fallen from its highest value | पोर्टफोलियो अपने सबसे ऊँचे स्तर से कितना गिरा |
| Paper trade | a pretend trade with practice money | अभ्यास के पैसों से किया गया नकली सौदा |
| Calibration | whether "60 in 100" really happens about 60 times in 100 | "100 में 60" कहने पर क्या सच में लगभग 60 बार होता है |
| Band | the range the chance could reasonably sit in | वह दायरा जिसमें संभावना हो सकती है |

Also: loan-to-deposit ratio, sector, index, volatility, India VIX, Sharpe ratio, stress test, exchange filing, quarter (Q2 FY27), total return. `Explain.glossary` = entries named in `glossary_terms` plus any entry whose `match` regex hits the paragraphs, at most 4, in order of first appearance. The glossary text is never generated at request time.

## 4. Market mood (`explain/mood.py`, no LLM)

Inputs from `/api/market`: `vix` (India VIX level, yfinance `^INDIAVIX`), `vix_chg` (day change %), `nifty_chg` (NIFTY 50 day change %, `^NSEI`).

```python
if vix >= 20 or abs(nifty_chg) >= 1.5 or vix_chg >= 10:   key = "jumpy"
elif vix < 14 and abs(nifty_chg) < 0.75:                  key = "calm"
else:                                                     key = "mixed"
```

| key | EN | HI |
|---|---|---|
| calm | "Markets are calm today. Prices are moving less than usual." | "आज बाज़ार शांत है। भाव सामान्य से कम हिल रहे हैं।" |
| mixed | "Markets are a bit unsettled today. Some ups, some downs." | "आज बाज़ार थोड़ा अस्थिर है। कुछ ऊपर, कुछ नीचे।" |
| jumpy | "Markets are jumpy today. Big moves are more likely, in both directions." | "आज बाज़ार में उथल-पुथल है। दोनों तरफ़ बड़े उतार-चढ़ाव हो सकते हैं।" |

Design data (VIX 12.84, NIFTY +0.42%) gives calm. If VIX is missing, use only the NIFTY rule with thresholds 0.75 and 1.5. The other strip tickers: `^BSESN`, `^NSEBANK`, `INR=X` (USD/INR, fallback `USDINR=X`).

## 5. UI strings and language switching

- `useLang()` holds `"en" | "hi"` in React context and `localStorage["sitn.lang"]`, sets `<html lang>`, and is read by every page. The toggle in the top bar switches at once without a reload.
- Static UI strings live in `i18n/en.ts` and `i18n/hi.ts` as flat keyed objects with the same keys. A missing Hindi key falls back to English and logs a console warning in development.
- Server text that is bilingual comes as `Record<Lang, string>` (mood, receipts' `plain`, caveats, polite reply). Agent debate turns stay in English in this build. The Hindi view shows them with a small "English" tag rather than machine-translating them on the fly.
- Numbers: `Intl.NumberFormat("en-IN")` in both languages (Latin digits, Indian grouping). Dates: `9 Dec 2026` / `9 दिसंबर 2026`.
- Font: the Hindi view needs a Devanagari face from tokens.css. Line height 1.6 for Devanagari.

## 6. Speech text normalisation (`explain/speech.py`)

`speech_text = paragraphs + opposite_line + learning line + short guardrail`, then normalised so the voice reads it correctly. `speech_lang` is `en-IN` or `hi-IN`.

| Pattern | English | Hindi |
|---|---|---|
| `₹10,01,240` | "10 lakh 1 thousand 240 rupees" | "10 लाख 1 हज़ार 240 रुपये" |
| `₹186` | "186 rupees" | "186 रुपये" |
| `3.46%` | "3.46 percent" | "3.46 प्रतिशत" |
| `62 in 100` / `100 में 62` | unchanged | unchanged |
| `25 bps` | "25 basis points" | "25 बेसिस पॉइंट" |
| `Q2 FY27` | "second quarter of financial year 27" | "वित्त वर्ष 27 की दूसरी तिमाही" |
| `NPA`, `RBI`, `NIFTY 50` | "N P A", "R B I", "Nifty fifty" | "एन पी ए", "आर बी आई", "निफ़्टी फ़िफ़्टी" |
| `HDFCBANK`, `HDFC Bank` | "H D F C Bank" | "एच डी एफ़ सी बैंक" |
| `[S1]`, emoji, `→`, `·` | removed, or "to" for arrows | removed, or "से" |
| `−8%` | "minus 8 percent" | "माइनस 8 प्रतिशत" |
| `4w` | "4 weeks" | "4 हफ़्ते" |

Indian number words: split into crore, lakh, thousand, remainder. Leave digits as digits (voices read them well), only add the unit words. A ticker to spoken-name table for the 40 stocks lives in `universe.py` (`spoken: {en, hi}`).

The short spoken guardrail: "This is education, not investment advice. These are practice trades only." / "यह शिक्षा के लिए है, निवेश की सलाह नहीं। ये सिर्फ़ अभ्यास के सौदे हैं।"

## 7. Voice (`hooks/useSpeech.ts`, Web Speech API)

```ts
function pickVoice(lang: "en-IN" | "hi-IN"): SpeechSynthesisVoice | null {
  const vs = speechSynthesis.getVoices();
  const order = lang === "hi-IN" ? ["hi-IN", "hi"] : ["en-IN", "en-GB", "en-US", "en"];
  for (const tag of order) {
    const v = vs.find(v => v.lang.replace("_", "-") === tag) ?? vs.find(v => v.lang.toLowerCase().startsWith(tag.toLowerCase()));
    if (v) return v;
  }
  return null;
}
```

1. Voices load late: call `getVoices()` once, and again on the `voiceschanged` event. Until then the Listen button shows a spinner for at most 2 s.
2. Split `speech_text` into sentences on `. ? !` and `।`. Create one `SpeechSynthesisUtterance` per sentence with `lang`, `voice`, `rate = 0.95`, `pitch = 1`.
3. Queue them all with `speechSynthesis.speak()`. On each utterance's `onstart`, set `activeSentence = i` so the card highlights that sentence (a soft background, not colour alone: also a left bar). `onend` of the last one resets the player.
4. Why per-sentence utterances instead of `onboundary`: boundary events do not fire for many network voices (including Chrome's Google voices), and long single utterances can stop after about 15 s in Chrome. If `onboundary` does fire with `name === "word"`, use `charIndex` for word-level highlight as a bonus.
5. Controls: Play, Pause (`speechSynthesis.pause()`), Resume (`resume()`), Stop (`cancel()`), speed 0.8 / 0.95 / 1.1. Always `cancel()` before starting, on language switch, on route change and on unmount.
6. Fallbacks:
   - No `window.speechSynthesis`: hide the Listen button, show "Voice is not available in this browser."
   - No Hindi voice: keep the button, show "No Hindi voice on this device. Playing in English instead?" with a one-tap switch to the English card audio. Do not read Hindi text with an English voice.
   - No `en-IN` voice: fall through to `en-GB`, then `en-US`, silently.
   - `onerror`: stop, toast "Voice stopped. Try again."
7. The top-bar Listen button reads the current page's main summary (each page registers a `speechText` string through context). On the Explain page it reads `Explain.speech_text`.
8. Demo machine check before judging: open Chrome on the presenting laptop, confirm that `hi-IN` appears in `speechSynthesis.getVoices()` and that sound comes out of the projector audio. Chrome on desktop ships a Hindi network voice, which needs internet.

Accessibility: the player has `aria-live="polite"` status text ("Playing sentence 2 of 6"), all controls are keyboard reachable, and nothing auto-plays.

## Hackathon shortcuts

1. English card + code-built opposite line + learning line first. Then Hindi, then the back-translation check, then voice.
2. The HDFC Bank cards (EN and HI) may be seeded from the brief text for the demo stock, marked `reviewed: true` only after a human Hindi speaker has read them.
3. Hindi for the other 39 stocks may be generated lazily on first request.
4. Readability checks may be reduced to sentence length and the number set.
5. The speech normaliser may cover only ₹, %, bps, tickers and receipt labels.
6. Word-level highlight and speed control are optional. Sentence highlight ships.

## Must not get wrong

- The opposite chance is always shown and spoken, and is built by code from `p_yes` so it can never disagree with the forecast.
- No imperative, no advice, in either language. Hindi goes through the Hindi banned list.
- The Explainer adds no fact or number that is not in a published, checked claim.
- A Hindi card that failed the back-translation check is never shown as reviewed.
- Never read Hindi text with an English voice, and never auto-play audio.
- Explain cards are tied to `(forecast_id, version)`. After a shock, the old card must not be shown for the new number.
- Mood is a rule on market data, not model output, and makes no prediction.
