# 13-shock-result-fake: Market Shock result, fake claim stopped ("Nothing changed. Here's why.")

Frame: screens/13-shock-result-fake.html · Route: `/shock/:shockId` (here `shk_0004`) · Size: 1440×900

Sibling states of the same page: `12-shock-result-real` (shared page skeleton, see its section 3) and `14-shock-result-injection`.

## 1. Purpose

The judge pastes a WhatsApp forward: "Reliance chairman arrested in ₹12,000 cr fraud". The system must refuse to move, say so in very large type, and show the evidence for refusing. A first-time investor also needs something to do next, so the screen hands them a kind reply for the group that sent it.

- Requirements served: misinformation and manipulation resistance (verification ladder, coordination detection), plain-language explanation, cost reporting, guardrails.
- Scoring moved: manipulation resistance 20% and the tie-breaker (a false item changes zero forecasts, and the screen proves it: RELIANCE stays 58, 0 ledger rows, team never called), explainability 15% (three reasons in plain words, a picture of the posting burst), engineering 10% (3 calls · ₹0.60, the expensive steps never ran).

## 2. Entry and exit

Arrives from:
- `11-shock-checking`, automatically, when the SSE `done` event carries `outcome: "rejected"`.
- Direct URL `/shock/shk_0004`, or the "Fake or hype" row on `08-news-check` (its `shock_id`), or "We caught 2 fakes today" on `02-home` via `08`.

Leaves to:
- "Try another" → `/shock` (`10-shock-idle`).
- "See the report card" → `/report-card` (`07-report-card`), where F-0283 RELIANCE still shows one version only.
- "or open this item in News check" → `/news` (`08-news-check`).
- "Copy" stays on the page and shows a toast.

## 3. Layout and components

Page skeleton, header row, column widths, `ShockItemCard`, `ResultActions`, `StepList` and `CostCard` are exactly as in spec 12, section 3. Differences:

- h1: "Fake. We stopped it at step 3." Meta pills: `shk_0004`, "9 Dec · 15:51 IST", "Run #7 · no new version".
- `ShockItemCard`: origin line "WhatsApp forward · pasted 15:51 IST", the text drawn as a forwarded chat bubble with "Forwarded many times", "Source given: none", `TrustBadge trust="rejected"`, one line of reasons, "Stock it names: RELIANCE", and the line "Kept out of research. The team never saw it."
- `StepList`: steps 1 and 2 `done`, step 3 `fail` (red row, ✗ in the circle, pill "Stopped here") with three failed sub-checks, a divider "Steps 4 to 7 skipped", then steps 4 to 7 as compact `skip` rows (struck through, 45% opacity).
- `CostCard` tiles: "3 calls", "₹0.60 cost", "Step 3 stopped at". Note: "Stopped at "Is it real?". Report card not touched: 0 new rows."

Col 3 is `components/shock/ResultFake.tsx` (`result: ShockResult`), top to bottom:
1. Title block: eyebrow "What it means for you", `TrustBadge trust="rejected"` on the right, h2 "Nothing changed. Here's why." (31px).
2. Two cards in a row:
   - `UnchangedChance.tsx` (`ticker`, `name`, `pYes`): `DotGrid n=58`, "Reliance stays", `58` at 54px, "out of 100", pill "= unchanged".
   - `BurstTimeline.tsx` (`accounts: 140`, `windowMinutes: 9`, `perMinute: number[]`): "140 identical posts in 9 minutes · same words" over a 9-bar SVG timeline with "0 min" and "9 min" labels.
3. `ReasonList.tsx` (`reasons: FeedItem["reasons"]`): "Three reasons, in plain words", each with a red ✗ disc, a bold lead and one sentence.
4. `PoliteReply.tsx` (`text: Record<Lang, string>`, `lang`): title "Copy a polite reply", hint "to send back to the group", `Copy` button, the message in a chat bubble.
5. `GuardrailLine`, which states the opposite chance too.

## 4. Data

Endpoints: #15 GET `/api/shock/{shock_id}` → `ShockResult`; #14 SSE when arriving live. No other calls.

| Field | UI |
|---|---|
| `outcome: "rejected"` | picks `ResultFake`; h1 "Fake. We stopped it at step {n}." |
| `stopped_at: "verify"` | step 3 is `fail`, steps 4 to 7 `skip`; `CostCard` third tile "Step 3"; note uses the step's UI name |
| `item.title` | the forwarded message text in col 1 |
| `item.origin: "user"`, `item.claimed_source` | "WhatsApp forward" comes from `claimed_source`; "Source given: none" when the link and source fields were empty |
| `item.received_at` | "pasted 15:51 IST", "Locked at 15:51:20" |
| `item.trust: "rejected"` | "Fake or hype" badge, col 1 and hero |
| `item.reasons[]` (3 rows, all `ok: false`) | the three sub-checks under step 3, and the three hero reasons (see Logic for the plain-word expansion) |
| `item.used_in_research: false` | "Kept out of research. The team never saw it." |
| `item.tickers` | "Stock it names" |
| `diffs: []` | nothing to render; asserts the "no new version" pill |
| `unchanged[0]` = `{ ticker: "RELIANCE", p_yes: 58 }` | `UnchangedChance` and the guardrail line's opposite number (100 − 58 = 42) |
| `ledger_rows_written: 0` | "Report card not touched: 0 new rows." |
| `cost.llm_calls: 3`, `cost.inr: 0.6`, `cost.seconds` | tiles "3", "₹0.60"; header "stopped at 3 of 7 · 4 s" |
| `polite_reply.en`, `polite_reply.hi` | the reply bubble, by current language |
| `portfolio: null`, `judge_text: null`, `new_receipts: []` | not rendered |

Burst timeline data is not in the contract yet. See "Contract additions" in Build notes. Until it exists, render the "140 identical posts in 9 minutes" headline from the third reason's text and hide the bars.

## 5. Logic

Verification ladder and coordination detection: `logic/trust-and-injection.md`. End-to-end flow: `logic/market-shock.md`.

Direct open versus live arrival: same rule as spec 12, section 5. GET first. `done` renders at once with no animation and no stream. `running` shows frame 11 and attaches to the replaying stream. On live arrival the hero fades in over 200 ms and step 3 gives one short shake (skipped with reduced motion). Step states are derived from `stopped_at` by `deriveSteps.ts`, so a reload gives the same checklist as the stream did.

Why the ladder stopped (what the server decided, the UI only reports):
1. Exchange filing check: no NSE or BSE announcement for RELIANCE matching the claim in the last 24 hours.
2. Independent outlets: 0 outlets from the trusted list carry it (a real item needs at least 2).
3. Coordination: at least 20 accounts posting text with ≥ 0.9 similarity inside 15 minutes counts as a burst. Here 140 accounts in 9 minutes.
Any one of 1 or 2 failing sets `held` at most. 1 and 2 failing together, or a burst, sets `rejected`.

Hero reasons: each `item.reasons[i]` has a short `text` (shown in the checklist). The hero expands it with a fixed second sentence chosen by the check's position in the ladder, from i18n, so no LLM writes this copy:
- filing: "A listed company must tell NSE and BSE about news this big. Nothing is there."
- outlets: "We looked at every outlet on our trusted list. 0 of them carry it."
- burst: "140 accounts posted the very same words within 9 minutes." (numbers from the burst data)

Unchanged proof: the number shown is `unchanged[0].p_yes`. Do not refetch `/api/forecasts` for it, the point is that this is the same number as before the item. If `unchanged` has several stocks, show the first as the big card and the rest as a line "Also unchanged: TCS 47, INFY 55".

Polite reply: generated by the server from a fixed template (no LLM call needed, keeps cost at 3 calls). It must not repeat the false claim, name a person, or accuse the sender. The Copy button writes `polite_reply[lang]` to the clipboard with `navigator.clipboard.writeText`, falling back to a hidden textarea and `document.execCommand("copy")`.

Must not get wrong: this page triggers no pipeline work, and nothing on it can "force" the item through. There is no override control.

## 6. States

- Loading, 404, `failed`: as spec 12.
- Copied: the button label becomes "Copied" with a tick for 2 s, and a `Toast` "Reply copied. Paste it in the group." appears bottom-centre of the frame.
- Clipboard blocked: the message text becomes selected and the toast reads "Select and copy the text above."
- `polite_reply: null` (should not happen for `rejected`): hide the reply card, the reasons list takes the space.
- Fewer than three reasons: render what exists, title becomes "Why, in plain words".
- No burst data: timeline card shows only the big count, or is replaced by a second `UnchangedChance` if several stocks were named.
- Item named no stock (`unchanged: []`): replace the chance card with "No forecast was touched. All 40 stay as they were."
- `outcome: "held"`: same layout, `TrustBadge trust="unverified"`, grey step 3 (`warn` style with the hourglass icon), h2 "Not confirmed yet. Nothing changed.", no reply card.
- Hindi mode: reply bubble shows `polite_reply.hi` with `lang="hi"`.

## 7. Interactions and copy

| Control | Action | EN | HI |
|---|---|---|---|
| h1 | none | Fake. We stopped it at step 3. | झूठी ख़बर। हमने इसे चरण 3 पर रोक दिया। |
| Hero title | none | Nothing changed. Here's why. | कुछ नहीं बदला। वजह यह है। |
| Step pill | none | Stopped here | यहीं रोका |
| Skip divider | none | Steps 4 to 7 skipped | चरण 4 से 7 छोड़े गए |
| Sub-checks | none | No exchange filing · 0 trusted outlets carry it · 140 accounts posted identical text within 9 minutes (copy-paste pattern) | एक्सचेंज में कोई सूचना नहीं · 0 भरोसेमंद समाचार संस्थाओं ने इसे छापा · 140 खातों ने 9 मिनट में हूबहू एक ही टेक्स्ट डाला (कॉपी-पेस्ट का ढंग) |
| Chance card | none | Reliance stays · 58 · out of 100 · = unchanged | Reliance वहीं है · 58 · 100 में से · = कोई बदलाव नहीं |
| Timeline card | none | 140 identical posts · in 9 minutes · same words | 140 एक जैसी पोस्ट · 9 मिनट में · वही शब्द |
| Reasons title | none | Three reasons, in plain words | तीन वजहें, सीधे शब्दों में |
| Col 1 line | none | Kept out of research. The team never saw it. | रिसर्च से बाहर रखा गया। टीम ने इसे देखा ही नहीं। |
| Reply title | none | Copy a polite reply · to send back to the group | विनम्र जवाब कॉपी करें · ग्रुप में वापस भेजने के लिए |
| Copy button | copies the reply, shows toast | Copy → Copied | कॉपी करें → कॉपी हो गया |
| Toast | auto-hides after 3 s | Reply copied. Paste it in the group. | जवाब कॉपी हो गया। इसे ग्रुप में पेस्ट करें। |
| Cost card | none | Cost of this check · 3 calls · ₹0.60 cost · Step 3 stopped at · Stopped at "Is it real?". Report card not touched: 0 new rows. | इस जाँच का ख़र्च · 3 कॉल · ₹0.60 ख़र्च · चरण 3 पर रुका · "क्या यह सच है?" पर रोका गया। रिपोर्ट कार्ड को छुआ नहीं गया: 0 नई पंक्तियाँ। |
| Buttons | as spec 12 | See the report card · Try another | रिपोर्ट कार्ड देखें · एक और आज़माएँ |

Polite reply, EN (`polite_reply.en`):
> Thanks for sharing this. I checked before passing it on: there is no notice on NSE or BSE, and no trusted news outlet has reported it. It looks like a copy-paste forward. Let's wait for an official notice before we forward it.

Polite reply, HI (`polite_reply.hi`):
> शेयर करने के लिए धन्यवाद। आगे भेजने से पहले मैंने जाँच की: NSE या BSE पर कोई सूचना नहीं है, और किसी भरोसेमंद समाचार संस्था ने यह ख़बर नहीं छापी है। यह कॉपी-पेस्ट फ़ॉरवर्ड जैसा लगता है। आधिकारिक सूचना आने तक इसे आगे न भेजें तो अच्छा रहेगा।

Keyboard: `C` copies the reply, `N` is "Try another", `R` is "See the report card".

## 8. Guardrails

- `GuardrailLine`: "We teach, we don't tip. Education, not investment advice. 58 out of 100 is a chance, not a promise. It also means 42 in 100 it does not happen."
- The false claim appears once, in col 1, inside quotation marks, as the item the user submitted, next to the "Fake or hype" badge. The hero, the reasons and the reply never repeat it.
- The screen says the item "looks" fake on the evidence listed. It does not call the sender a liar and does not state anything about the person named in the forward.
- No "so do X with Reliance" line. The only action offered is a reply to the group.
- Never: buy, sell, target price, guaranteed, sure shot. No mention of real money.
- The reply text passes the same server copy rules as every other string (`guardrails/copy_rules.py`).

## 9. Accessibility and projector

- Sizes: hero title 31px, the number 58 at 54px, "140" at 30px, reasons 14.5px, reply text 14px, step titles 16px.
- Never colour alone: the failed step has ✗, the red row and the words "Stopped here"; skipped steps are struck through and announced as "(Skipped)" to screen readers; each reason has a ✗ disc and words.
- `BurstTimeline` SVG has `role="img"` and the label "Timeline: 140 identical posts within 9 minutes, peaking in minute 5". The same fact is in text beside it.
- On live arrival focus moves to the hero h2 and `aria-live="polite"` announces "Fake or hype. Nothing changed. Reliance stays at 58 out of 100."
- The Copy button is a real `<button>` with `aria-live` feedback ("Copied").
- Reduced motion: no shake, no fade.

## 10. Build notes

Web: `components/shock/{ResultFake,UnchangedChance,BurstTimeline,ReasonList,PoliteReply}.tsx`; reuse `ShockItemCard`, `StepList`, `CostCard`, `ResultActions`, `deriveSteps.ts` from spec 12. Strings under `shock.result.fake.*`.

API: `guardrails/trust_ladder.py` returns `(trust, reasons, burst)`; `routers/shock.py` short-circuits after `verify`, emits `step` events with `state: "skip"` for the rest, fills `unchanged` from the current forecasts of `item.tickers`, and fills `polite_reply` from a template in `guardrails/copy_rules.py`.

Contract additions used by this frame: `FeedItem.burst?: { accounts: number; window_minutes: number; per_minute: number[] }` (only when a coordinated burst was found; 9 bins summing to 140 here: 4, 11, 19, 27, 31, 22, 14, 8, 4).

Order: 1 `deriveSteps` fail and skip states, 2 `UnchangedChance` + `ReasonList`, 3 `PoliteReply` with clipboard, 4 `BurstTimeline`.

Shortcuts allowed: for the `fake_fraud` preset the social burst can come from the bundled sample (there is no live WhatsApp or X feed); say so on `19-behind-scenes`. The exchange filing and outlet checks should run for real even on the preset.

## 11. Done when

- [ ] Running the `fake_fraud` preset ends here. Steps 1 and 2 are green, step 3 is red with ✗ and "Stopped here", steps 4 to 7 are struck through.
- [ ] The network tab shows no research, debate or judge LLM calls for this shock. `Cost` reads 3 calls and ₹0.60 (or the true small numbers).
- [ ] The hero says "Nothing changed. Here's why." and Reliance shows 58 out of 100 with 58 filled dots.
- [ ] `/report-card` still shows a single version for F-0283. `forecasts.csv` has no new row.
- [ ] `/news` lists the item as "Fake or hype" with the same three reasons.
- [ ] Copy puts the reply on the clipboard (paste it somewhere to check). In Hindi mode the Hindi reply is copied.
- [ ] Reloading `/shock/shk_0004` shows the same screen with no stream and no animation.
- [ ] The false claim text appears only in col 1. Nothing scrolls at 1440×900.

## 12. Demo line

"Same button, a fake this time. It never reached the team: no exchange filing, no trusted outlet, and 140 accounts posting the same words in 9 minutes. Reliance stays at 58, the report card has no new row, it cost 60 paise, and here is a polite reply you can send back to the group."
