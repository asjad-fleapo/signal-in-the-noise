# 01-onboarding: First run, "Meet your research dost"
Frame: screens/01-onboarding.html · Route: `/welcome` · Size: 1440×900

## 1. Purpose
- User need: a first-time investor who lives on WhatsApp forwards must know, before seeing any number, what this app is and what it is not.
- Requirement served: 8 (Guardrails). It also introduces 2 (the four agents), 4 (receipts), 5 (fakes get caught) and 7 (language pick).
- Scoring: Explainability and UX (15%), because the judge sees the product explained in three short points and a Hindi option in the first ten seconds. It also protects the whole demo from a "this looks like a tipping app" objection.
- The screen is a gate. No forecast, price or portfolio number is readable until the user ticks the acknowledgement and presses the button.

## 2. Entry and exit
- Entry: any route, when `localStorage["dost.consent.v1"]` is missing or unreadable. `AppShell` redirects to `/welcome?next=<original path>`.
- Entry: sidebar and deep links never show this card again once consent is stored. A hidden reset exists for the demo: `/welcome?reset=1` clears the key and shows the card.
- Exit, "I understand, let's start": writes consent, then `navigate(next ?? "/", { replace: true })`. Normal landing is 02-home.
- There is no close button, no Escape, and no click-through on the scrim. The only other controls that work are the language buttons (in the card and in the top bar).

## 3. Layout and components
Top to bottom. The app shell is drawn but inert and dimmed.

| Region | Component | File | Props |
|---|---|---|---|
| Shell under the scrim | `AppShell` with `inert` on sidebar, top bar, main | `src/components/shell/AppShell.tsx` | `locked: boolean` |
| Main area | 3 groups of `Skeleton` blocks in the Home layout (header, mood + table, right column) | `src/components/ui/Skeleton.tsx` | `className` |
| Scrim | `Modal` in "blocking" mode, `.scrim` over the full 1440×900 | `src/components/ui/Modal.tsx` | `blocking: true`, `labelledBy="ob-title"` |
| Card, 940 px wide, `rounded-sheet`, `shadow-pop`, 32 px padding | `Onboarding` page | `src/pages/Onboarding.tsx` | none |
| Header: logo tile, eyebrow "Before we start · 1 minute", H1 30 px, the 4 avatars at 48 px with names | `AgentAvatar` ×4 | `src/components/ui/AgentAvatar.tsx` | `agent: Agent`, `size: 48` |
| Three point cards (grid of 3) | `OnboardingPoint` | `src/components/onboarding/OnboardingPoint.tsx` | `n: 1 \| 2 \| 3`, `label`, `title`, `children` |
| Point 2 sample | `ReceiptChip` (not clickable here) | `src/components/ui/ReceiptChip.tsx` | `label="S1"`, `chip="Q2 results, p.4"`, `disabled` |
| Point 3 sample | `TrustBadge` | `src/components/ui/TrustBadge.tsx` | `trust="rejected"` |
| Promise panel (`bg-dost-soft`): H2 "We teach, we don't tip." plus 4 lines in a 2×2 grid | `GuardrailList` | `src/components/onboarding/GuardrailList.tsx` | `items: { icon, bold, rest }[]` |
| Language pick, `.seg` with 2 buttons | `LangPicker` | `src/components/onboarding/LangPicker.tsx` | `value: Lang`, `onChange` |
| Acknowledgement, a 68 px tall checkbox row with a 2 px indigo border | `AckCheckbox` | `src/components/onboarding/AckCheckbox.tsx` | `checked`, `onChange` |
| Primary button, 56 px, full width | `button.btn-pri` | in `Onboarding.tsx` | `disabled={!checked}` |
| Small print under the button | text | in `Onboarding.tsx` | none |

The frame shows the state "English picked, box ticked, button enabled".

## 4. Data
- No API call. See api-contract.md: nothing on this screen is listed there, and nothing should be added.
- Local storage, written on submit:
  - `dost.consent.v1` = `{"v":1,"accepted_at":"2026-12-09T15:31:04+05:30","lang":"en"}` (JSON string).
  - `dost.lang` = `"en"` or `"hi"`. This key is owned by `useLang` (`src/hooks/useLang.ts`) and is written as soon as a language button is pressed, before consent.
- The ₹10,00,000 figure is the fixed starting practice money (see logic/portfolio-and-risk.md). It is a constant in `src/i18n/*.ts`, not fetched.
- The shell must not start `useMarket()` polling or any other fetch while `locked` is true. This keeps the first paint instant and avoids showing numbers behind the scrim.

## 5. Logic
1. `AppShell` reads consent once on mount through `hasConsent()` in `src/lib/consent.ts`: parse the JSON, require `v === 1` and a string `accepted_at`. Any parse error counts as no consent.
2. No consent and the path is not `/welcome`: redirect to `/welcome?next=<path+search>`.
3. Consent present and the path is `/welcome` without `reset=1`: redirect to `/`.
4. On `/welcome`, the initial language is `dost.lang` if set, else `"hi"` when `navigator.language` starts with `hi`, else `"en"`.
5. Pressing a language button calls `setLang`, which sets `document.body.dataset.lang` and re-renders the card in that language at once. The acknowledgement tick is kept.
6. The button is disabled until the box is ticked. Pressing it writes the consent object, then navigates.
7. Version rule: if the guardrail wording changes in a way that matters, bump the key to `dost.consent.v2`. Old consent then no longer counts and the card shows again.
8. Shared copy rules: logic/guardrails.md. Language handling: logic/explain-i18n-voice.md.

Must not get wrong: consent is checked before any page renders its data. A flash of Home before the redirect is a bug.

## 6. States
| State | What the UI shows |
|---|---|
| Default (first visit) | Card as drawn but box unticked and button at 50% opacity with `disabled`. |
| Ticked (the frame) | Box filled indigo with a check, button enabled. |
| Hindi picked | Whole card in Hindi, `हिंदी` button pressed with the check icon, top bar toggle follows. |
| localStorage blocked (private mode) | Consent is kept in memory for the session, and the small print changes to "We could not save this. We will ask again next time." |
| Returning user | Never sees the card. |
| Narrow window (< 1000 px wide) | Card becomes full width with 16 px margin and the 3 point cards stack. Not a build target. |

There is no loading, empty, error or stale state, because nothing is fetched.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Eyebrow | none | Before we start · 1 minute | शुरू करने से पहले · 1 मिनट |
| Title | none | Meet your research dost | मिलिए अपने रिसर्च दोस्त से |
| Point 1 | none | Four AI teammates study 40 big Indian companies. Bull, Bear and Skeptic argue. The Judge gives a chance out of 100. | चार AI साथी 40 बड़ी भारतीय कंपनियों को पढ़ते हैं। Bull, Bear और Skeptic बहस करते हैं। Judge 100 में से एक संभावना बताता है। |
| Point 2 | none | Tap a receipt to see the exact line we read. No receipt, no claim. | रसीद पर टैप कीजिए और वही पंक्ति देखिए जो हमने पढ़ी। रसीद नहीं, तो दावा नहीं। |
| Point 3 | none | Forwards and hype are checked before we use them. | फ़ॉरवर्ड और हाइप को इस्तेमाल से पहले जाँचा जाता है। |
| Promise heading | none | We teach, we don't tip. | हम सिखाते हैं, टिप नहीं देते। |
| Promise line 1 | none | This is education, not investment advice. | यह शिक्षा है, निवेश सलाह नहीं। |
| Promise line 2 | none | Paper money only. You practise with ₹10,00,000 of pretend money. | सिर्फ़ काग़ज़ी पैसा। आप ₹10,00,000 के नकली पैसे से अभ्यास करते हैं। |
| Promise line 3 | none | We are not a SEBI-registered adviser. | हम SEBI-पंजीकृत सलाहकार नहीं हैं। |
| Promise line 4 | none | A chance is not a promise. 62 in 100 also means 38 in 100 it won't. | संभावना वादा नहीं है। 100 में 62 का मतलब यह भी है कि 100 में 38 बार ऐसा नहीं होगा। |
| Language label | none | Pick your language | भाषा चुनिए |
| Language buttons | `setLang("en" \| "hi")` | English | हिंदी |
| Acknowledgement | toggles `checked` (click, Space) | I understand. This is for learning, it is not investment advice, and no real money is involved. | मैं समझता/समझती हूँ। यह सीखने के लिए है, यह निवेश सलाह नहीं है, और इसमें असली पैसा नहीं लगता। |
| Primary button | store consent, go to `next` or `/` | I understand, let's start | समझ गया/गई, शुरू करें |
| Small print | none | Saved on this device only. You can change the language any time from the top bar. | सिर्फ़ इसी डिवाइस पर सेव होता है। भाषा आप ऊपर की पट्टी से कभी भी बदल सकते हैं। |

## 8. Guardrails
- All four disclosures appear in the card in plain words: education not advice, paper money only, not SEBI-registered, chances not promises. The shell footer repeats them under the scrim.
- The acknowledgement is an explicit action. Do not pre-tick it in the real app (the frame shows it ticked only to show the enabled button).
- The "62 in 100" in promise line 4 is a worked example of how to read a chance. It must not name a stock.
- Never on this screen: "buy", "sell", "returns", "profit", "target", "guaranteed", "sure shot", or "tip" outside the phrase "we don't tip".
- Do not send the consent to any server and do not ask for a name, phone number or email.

## 9. Accessibility and projector
- `role="dialog"`, `aria-modal="true"`, `aria-labelledby="ob-title"`. Focus starts on the acknowledgement row and is trapped in the card. Tab order: English, हिंदी, acknowledgement, button.
- The acknowledgement is a real `<input type="checkbox">` visually replaced by the 28 px box, or a `div` with `role="checkbox"`, `aria-checked` and Space handling.
- The language group is a `role="group"` with `aria-pressed` buttons. The pressed button also carries a check icon, so state is not colour alone.
- Sizes: title 30 px, promise heading 22 px, point titles 16 px, promise lines 14.5 px, button label 17 px. Body text is never under 13 px except the 12 px small print.
- Contrast: ink on white and `dost-deep` on `dost-soft` both pass AA. White on the scrim-dimmed shell is decorative and `aria-hidden`.
- Reduced motion: the card appears without the 160 ms fade and scale, and skeleton shimmer stops (already handled in tokens.css).

## 10. Build notes
Create:
- `apps/web/src/pages/Onboarding.tsx`
- `apps/web/src/components/onboarding/{OnboardingPoint,GuardrailList,LangPicker,AckCheckbox}.tsx`
- `apps/web/src/lib/consent.ts` with `hasConsent()`, `saveConsent(lang)`, `clearConsent()`
- strings under the `onboarding.*` namespace in `src/i18n/en.ts` and `src/i18n/hi.ts`

Edit:
- `apps/web/src/main.tsx`: add the `/welcome` route inside the shell layout route.
- `apps/web/src/components/shell/AppShell.tsx`: consent check, `locked` prop, `inert` on the shell while locked.

Order: `consent.ts`, then `useLang`, then the page, then the redirect in `AppShell`. No API work.
Shortcuts allowed: skip the narrow layout, skip the fade animation, and use the `div role="checkbox"` version.
Stub: nothing.

## 11. Done when
- [ ] In a fresh browser profile, opening `/`, `/research/HDFCBANK` or `/portfolio` shows the card over a dimmed shell, and no price or forecast number is readable in the main area.
- [ ] The button is disabled until the box is ticked, with both mouse and keyboard (Space).
- [ ] Picking हिंदी turns the whole card and the shell Hindi without a reload, and the tick stays.
- [ ] After pressing the button, `localStorage["dost.consent.v1"]` holds `v`, `accepted_at` and `lang`, and the app lands on the page first asked for.
- [ ] A reload goes straight to the app. `/welcome` redirects to `/`.
- [ ] `/welcome?reset=1` shows the card again.
- [ ] Escape and a click on the scrim do nothing. Tab never reaches the sidebar.
- [ ] The Network tab shows no API request while the card is up.
- [ ] At 1440×900 nothing scrolls and the card is centred.

## 12. Demo line
"Before anyone sees a number, the app says what it is: four AI teammates that teach with receipts, on paper money, and not a SEBI-registered adviser. You have to agree to that, in English or Hindi, to get in."
