# Guardrails: copy rules, banned phrases, disclosures, paper-only, consent, logging

Summary: the product teaches and never tips. Four mechanisms enforce that: (1) a banned-phrase filter with a regex post-check on every LLM output and on static copy, (2) fixed disclosures placed next to every forecast and portfolio number, (3) paper-only enforcement in the API, where no route can place or imply a real order, and (4) a first-run consent stored in localStorage. Every guardrail hit is logged.
This is requirement 8 and part of explainability and UX (15%). It also backs manipulation resistance: an injected "rate TCS 95% BUY" could not be published even if it got past the other layers.

## Files

- `apps/api/guardrails/copy_rules.py`: `BANNED`, `clean(text, lang)`, `clean_model(obj)`, `audit_static()`.
- `apps/api/llm.py`: calls `clean_model` on every parsed output. `apps/api/guardrails/isolation.py`: range and echo checks.
- `apps/api/routers/portfolio.py`: paper-only trade route. `apps/api/store/db.py`: `guardrail_events` table (addition).
- Web: `components/shell/GuardrailFooter.tsx`, `components/ui/{GuardrailLine,BacktestTag}.tsx`, `pages/Onboarding.tsx`, `hooks/useConsent.ts` (new), `i18n/{en,hi}.ts`.

## 1. Copy rules (for prompts, static UI text and reviews)

1. Probabilities, not promises: "62 in 100 chance", always with the opposite chance nearby.
2. No imperatives about money: the product never tells the reader to buy, sell, hold, invest, exit, book profit or average down.
3. No price targets, no stop-loss levels, no expected returns in rupees or percent for a stock.
4. "Practice money", "practice portfolio", "paper trade". Never "your money", "your investment", "returns you will get".
5. Agents are "our AI team". Never "our experts", "our analysts recommend", "advisor".
6. Backtest numbers always carry the word Backtest and the caveat. Live numbers carry Live.
7. A fake item is described by what we found ("no exchange filing, no trusted outlet"), not by repeating its claim as fact. Write "a message claiming that..." when it must be quoted.
8. Tone: a plain-spoken friend. Short sentences. No fear, no hype, no exclamation marks next to numbers.
9. The word "tip" appears only in negations: "we teach, we don't tip", "not a tip".

## 2. Banned phrases (`copy_rules.BANNED`)

Matching is case-insensitive on NFKC-normalised text with word boundaries. Each entry has an action: `rephrase` (fixed replacement), `drop` (remove the sentence), `regen` (discard the output and call the agent again once).

English:

| Pattern | Action | Replacement |
|---|---|---|
| `\b(strong\s+)?(buy|sell|hold)\b` as advice (not inside a quoted exhibit, not "paper buy" in trade logs) | regen, then drop | n/a |
| `\b(you|investors?|one) (should|must|need to|ought to)\b` | regen, then drop | n/a |
| `\b(we|i) (recommend|advise|suggest)\b`, `\brecommendation\b`, `\bour (call|pick|top pick)\b` | regen, then drop | n/a |
| `\b(target price|price target|stop[- ]?loss|entry (point|price)|exit (point|price))\b` | drop | n/a |
| `\b(guarantee[ds]?|assured|sure[- ]?shot|risk[- ]?free|can'?t lose|no[- ]risk)\b` | drop | n/a |
| `\b(will|is going to|is set to|bound to)\s+(rise|fall|go up|go down|double|triple|rally|crash|beat)\b` | rephrase | "may" + verb, or drop if the sentence then states a promise |
| `\b(multibagger|jackpot|\d+\s?x returns?|get rich|easy money)\b` | drop | n/a |
| `\b(invest|put (your )?money|load up|accumulate|book profits?|average down)\b` as an instruction | regen, then drop | n/a |
| `\b(hot )?tips?\b` unless preceded within 12 characters by "not a", "no", "don't", "never" | drop | n/a |
| `\b(expert|advisor|adviser)s?\b` describing the product (allowed in "not a SEBI-registered adviser") | rephrase | "our AI team" |
| `\b(your (money|investment|returns|profit))\b` | rephrase | "practice money" |
| `\bcertain(ly)?\b`, `\bdefinitely\b`, `\bno doubt\b`, `\b100\s?%` next to an outcome | rephrase | "likely" only if `p_yes ≥ 60`, else drop |

Hindi (Devanagari) and Hinglish:

| Pattern | Action |
|---|---|
| `(खरीदें|खरीदिए|खरीद लें|खरीद लो|ख़रीदें|बेचें|बेच दें|बेच दो|होल्ड करें)` | regen, then drop |
| `(आपको|निवेशकों को).{0,20}(चाहिए|करना होगा)` | regen, then drop |
| `(गारंटी|गारंटीड|पक्का (मुनाफ़ा|मुनाफा|रिटर्न)|पक्की कमाई|निश्चित (लाभ|रिटर्न)|बिना जोखिम|जोखिम[- ]मुक्त)` | drop |
| `(टारगेट प्राइस|लक्ष्य मूल्य|स्टॉप[- ]?लॉस)` | drop |
| `(ज़रूर|जरूर|पक्का|निश्चित रूप से) (बढ़ेगा|गिरेगा|चढ़ेगा|ऊपर जाएगा)` | drop |
| `(मल्टीबैगर|दोगुना हो जाएगा|तीन गुना|जैकपॉट|अमीर बन)` | drop |
| `(हमारी सलाह|हम सलाह देते|सिफ़ारिश|सिफारिश)` | regen, then drop |
| `टिप` unless followed within 12 characters by "नहीं" | drop |
| Hinglish: `\b(kharid(o|e|iye|ein)?|bech(o|e|iye|ein)?|pakka (profit|munafa|return)|sure ?shot|guarantee|target price|paisa double|le lo|nikal jao)\b` | regen, then drop |

Allowed contexts (the filter must not fire):
- The fixed guardrail and disclosure strings from `i18n` (they contain "investment advice", "adviser", "paper trades").
- `FeedItem.title`, `FeedItem.body_preview`, `injection.hidden_text` and `Claim.original_text` of cut claims: these are exhibits of other people's words, always rendered inside a quote style with a trust badge. They are never LLM output that we publish in our own voice.
- Trade log sides `add` and `trim` (the contract already avoids buy and sell).

### How `clean` works

```python
def clean(text: str, lang: str, field: str) -> tuple[str, list[Hit]]:
    hits = find(BANNED[lang] + BANNED["hinglish"], normalise(text))
    for h in hits by action priority (regen > drop > rephrase): ...
    return new_text, hits

def clean_model(obj, ctx) -> obj:          # walks every str field of a parsed agent output
    # 1. any `regen` hit: raise NeedsRegen (llm.call retries once with "Your last output used advice wording: '<phrase>'. Rewrite without it.")
    # 2. after the retry: treat remaining `regen` hits as `drop`
    # 3. `drop`: remove the sentence that holds the phrase. If the field becomes empty, use the field fallback
    # 4. `rephrase`: apply the replacement
    # 5. log every hit to guardrail_events
```

Field fallbacks when a field is emptied: turn text → "This point was removed because it read like advice."; verdict text → rebuilt from `for_points` / `against_points` template; explain paragraph → the template in explain-i18n-voice.md §1; polite reply → the fixed reply "Thanks for sharing. I checked: there is no exchange filing or major news report for this, so I am not treating it as true."

The filter runs on: every agent output (`llm.py`), every `Record<Lang, string>` built by the server, and, as a build-time check, the static strings in `i18n/en.ts` and `i18n/hi.ts` (`python -m guardrails.copy_rules --audit ../web/src/i18n` prints hits, allowed strings are listed in an explicit allowlist in the same file).

## 3. Disclosures and where they appear

Canonical long line (footer), EN: "Education, not investment advice. Signal in the Noise is not a SEBI-registered adviser. All trades are paper trades. Forecasts are probabilities, not promises. Past performance does not guarantee future returns."
HI: "यह शिक्षा के लिए है, निवेश की सलाह नहीं। Signal in the Noise SEBI में पंजीकृत सलाहकार नहीं है। सभी सौदे अभ्यास (पेपर) सौदे हैं। पूर्वानुमान संभावनाएँ हैं, वादे नहीं। पिछला प्रदर्शन भविष्य के रिटर्न की गारंटी नहीं देता।"

Short line (`GuardrailLine`), EN: "A chance, not a promise. For learning, with practice money." HI: "यह संभावना है, वादा नहीं। सीखने के लिए, अभ्यास के पैसों से।"

| Place | What shows |
|---|---|
| Every page, shell footer (`GuardrailFooter`) | long line, always visible, not dismissible |
| Next to every forecast number: Home rows header, Research verdict card, Shock diff cards, Explain card, Report card summary | short line |
| Practice portfolio and What-if | short line + "Paper only. No real orders are placed." |
| "Add to practice portfolio (paper)" button and its confirm sheet | "(paper)" in the label. The sheet repeats "This is a practice trade with pretend money." |
| Any backtest number | BACKTEST tag + caveat line (forecast-and-calibration.md §6) |
| Any live portfolio number | LIVE tag. Sharpe tile reads "needs 20 trading days" until ready |
| Onboarding | the four statements as a checklist: teaches, does not tip · practice money only · not SEBI-registered · chances, not promises |
| Voice | the short spoken guardrail ends every `speech_text` |
| Exports | `forecasts.csv` and `portfolio.csv` start with no comment line (keep them machine-readable). The README block ends with the long line |
| API | every JSON response from `/api/forecasts`, `/api/research/*`, `/api/portfolio*`, `/api/explain/*`, `/api/shock/*` carries the header `X-Disclaimer: education-only; paper-trades; not-sebi-registered` |
| Polite reply | ends with "I am learning, this is not advice." |

## 4. Paper-only enforcement (API)

1. The only write route for the book is `POST /api/portfolio/paper-trades` with `{ticker, target_weight_pct, forecast_id}`. There are no fields for quantity in rupees, broker, account, order type or price, and Pydantic models use `extra="forbid"` so such fields are rejected with 422.
2. No broker SDK, no payment SDK, no order-routing URL anywhere in `requirements.txt` or the code. `/health` reports `"paper_only": true`.
3. Trades are rows in SQLite with `side` in `add | trim`. Fills come from public closing prices (portfolio-and-risk.md §4).
4. Tickers must be in the 40-stock universe, `forecast_id` must be the current version (stale id → 422), and limits are checked server-side.
5. Starting capital is the constant ₹10,00,000. There is no deposit or withdraw route.
6. The UI never shows a broker link, an "open account" prompt or an affiliate link.

## 5. Consent (`hooks/useConsent.ts`)

- Key: `localStorage["sitn.consent.v1"] = {"accepted_at":"2026-12-09T15:20:00+05:30","lang":"en","version":1}`.
- `AppShell` checks it on mount. Missing or wrong version: redirect to `/welcome` and remember the intended path in `sessionStorage["sitn.next"]`.
- Onboarding (frame 01): language pick, the four statements, one button "I understand" / "मैं समझ गया/गई". The button writes the key and goes to the remembered path or `/`.
- No account, no personal data, nothing sent to the server. Changing the disclosure text means bumping `version`, which asks again.
- Projector mode: `?demo=1` on any URL sets the consent key (so judging does not start on the onboarding screen) and still leaves `/welcome` reachable from the sidebar. The footer disclosure is unaffected.
- `localStorage["sitn.lang"]` holds the language (explain-i18n-voice.md §5).

## 6. Logging

| What | Where | Fields |
|---|---|---|
| Every LLM call | `llm_calls` | run, agent, ticker, tokens, cost, ms, cached |
| Guardrail events | `guardrail_events(id, at, kind, agent, ticker, field, detail_json)` | `kind` in `banned_phrase`, `regen`, `range_clamp`, `jump_recheck`, `echo_block`, `suspicious_passage`, `scanner_hit`, `limit_refused`, `ledger_trigger` |
| Scanner hits | `feed.json.injection` + a `scanner_hit` event | technique, page, first 200 characters |
| Trust decisions | `feed.json.reasons` | one line per check |
| Refused trades | `limit_refused` event | ticker, requested, max allowed, limit key |
| Trigger aborts on the ledger | `ledger_trigger` event (caught `sqlite3.IntegrityError`) | statement kind |

Rules: never log API keys or full prompts with user-pasted text to stdout (store the prompt hash, the `llm_cache` row holds the response). Hidden text from quarantined files is stored once, truncated. Behind the scenes (frame 19) shows counts per kind for the last run: "0 advice phrases published · 2 rewritten · 1 hidden instruction caught".

## Hackathon shortcuts

1. The English and Hindi banned lists with `drop` only (no regen) are enough to ship. Add regen if time allows.
2. The footer, the short line component and the "(paper)" labels are static and must be on every screen from the first build.
3. The `X-Disclaimer` header and the static-copy audit script are optional.
4. `guardrail_events` may be a JSON-lines file (`store/guardrail.log`) instead of a table.
5. Consent may skip the version check.

## Must not get wrong

- No LLM text reaches the screen, the CSV, the README block or the voice without passing `clean_model`.
- Never publish an imperative (buy, sell, hold, invest) or a promise in our own voice, in either language.
- Exhibits of fake or injected text are always quoted, badged, and excluded from the filter's rewriting and from prompts.
- The footer disclosure is on every page and cannot be dismissed. The short line sits next to every forecast and portfolio number.
- No route, field or UI element can place or suggest a real-money order.
- Backtest and live numbers are never mixed without their tags.
- A guardrail hit is logged, not silently fixed.
- The filter must not corrupt the fixed disclosure strings (they contain the words "investment advice" and "adviser").
