# 09-add-item: Paste something to check
Frame: screens/09-add-item.html · Route: `/news?add=1` · Size: 1440×900

## 1. Purpose
- User need: "I just got this forward. Is it true, and does it change anything?" The modal lets anyone hand the system a news line, a link or a PDF from the News check page.
- Requirement served: 5 (manipulation rejection starts here: nothing a user submits is trusted until checked) and the live Market Shock moment (judges add a feed item and re-run).
- Scoring it moves: manipulation resistance (20%) because the copy and the flow make "check first" the default. Explainability and UX (15%) because the form is three fields and one button.

## 2. Entry and exit
Arrive from:
- 08-news-check, the "Paste something to check" button.
- A direct link to `/news?add=1`.

Leave to:
- "Check & re-think" with a `202` response: `/shock/:shockId` (11-shock-checking), which streams the run and ends in 12, 13 or 14.
- "Cancel", the close button, Escape, or a click on the scrim: back to `/news` (08), with focus returned to the "Paste something to check" button.

The same form, without the modal chrome, is the composer on 10-shock-idle. Both submit to the same endpoint.

## 3. Layout and components
Behind the modal: 08-news-check, unchanged, under a `.scrim` (it is `inert` and `aria-hidden` while the modal is open).

Modal: `AddItemModal` in `src/components/news/AddItemModal.tsx`, built on `Modal` (`src/components/ui/Modal.tsx`, props `open`, `onClose`, `labelledBy`, `width = 620`). White, radius 28, padding 24, centred in the 1440×900 frame, about 590px tall.

Top to bottom:
1. Title "Paste something to check" (24px) and helper "A news line, a WhatsApp forward, a link or a PDF." Close button (40px circle) on the right.
2. Tabs (`.seg`, full width, `role="tablist"`): Paste text (selected), Link, Upload PDF.
3. Body, by tab. Shared form: `ShockForm` in `src/components/shock/ShockForm.tsx`, props `mode: "text" | "url" | "file"`, `value`, `onChange`, `disabled`, `variant: "modal" | "page"`.
   - Paste text: label "What does it say?", a textarea 104px high, 18px text, holding "RBI hikes repo rate by 25 bps to 5.75% in surprise move", counter "55 / 4,000".
   - Link: one URL input in the same box.
   - Upload PDF: a drop zone in the same box ("Drop a PDF here, up to 5 MB"), then the file name and size once chosen.
4. Source field: label "Where did you see it? (optional)", input 44px. When the value parses as a URL, a `LinkPreview` row (`src/components/shock/LinkPreview.tsx`, props `url`) shows a domain tile, a title and the domain, with the note "Link not checked yet".
5. Note (`bg-dost-soft`): "We check it first. Nothing changes until it's confirmed."
6. Footer: helper "Takes about a minute. You will see every step.", `Cancel` (`.btn-sec`), `Check & re-think` (`.btn-go`, 52px high).

## 4. Data
One call, on submit: `POST /api/shock` (api-contract.md §13), `multipart/form-data`.

| Form control | Field | Notes |
|---|---|---|
| Paste text textarea | `text` | at most 4,000 characters, trimmed |
| Link tab input | `url` | must start with `http://` or `https://` |
| Upload PDF | `file` | `application/pdf`, at most 5 MB |
| Where did you see it? | `claimed_source` | free text or a URL, optional |
| (not in the modal) | `preset` | only sent by the quick-picks on 10-shock-idle |

At least one of `text`, `url`, `file` must be present.

Responses:
| Status | Body | UI |
|---|---|---|
| `202` | `{ shock_id: "shk_0003", feed_id: "fd_0142" }` | close the modal, `navigate("/shock/shk_0003")` |
| `409` | `{ code: "shock_in_progress", detail, shock_id? }` | inline message with a link to the running check (see Contract additions) |
| `413` | `{ code, detail }` | inline: file is too big |
| `415` | `{ code, detail }` | inline: not a PDF |
| `422` | `{ code, detail }` | inline: nothing to check, or the link is not valid |
| network or 5xx | none | inline: could not send, nothing changed, try again |

Add `apiPostForm(path, FormData)` to `src/api.ts`. Do not set the `Content-Type` header by hand, the browser adds the boundary.

Link preview: no network call from the browser. `LinkPreview` only parses the URL with `new URL()` and prints the host. The title line is a fixed map for known official hosts (`rbi.org.in` gives "Press release · Monetary policy" style labels, `nseindia.com`, `bseindia.com`, `sebi.gov.in`) and the bare host for anything else. Real verification happens on the server in the `verify` step.

Contract additions used here: `shock_id` of the running shock on the `409` body, so the UI can link to it.

## 5. Logic
1. The modal opens when the URL has `add=1`. Opening and closing only changes the query string, so Back closes the modal.
2. The selected tab decides which one of `text`, `url`, `file` is sent. Switching tabs keeps what was typed in each tab, but only the active tab's value is submitted.
3. `Check & re-think` is disabled until the active tab has a valid value: text with at least 8 non-space characters, a parseable URL, or a PDF within the size limit.
4. Client checks before sending: text length at most 4,000 (the counter turns `bear-deep` and the button disables above that), file type and size. The server repeats all checks.
5. On submit: disable the whole form, change the button label to "Sending…", send the request once. Ignore a second click or Enter.
6. On `202`: invalidate the feed cache key, then navigate. The item is already saved server side with `origin: "user"` and no trust value that lets agents read it.
7. The text is sent exactly as typed. No trimming of inner whitespace, no autocorrect, no rewriting. The pipeline keeps the original for the record (`logic/market-shock.md`).
8. Must not get wrong: the modal never shows a trust badge, a tick or the word "verified" for what the user typed. The link preview says "Link not checked yet" even for `rbi.org.in`, because a look-alike domain is exactly what we are guarding against.
9. Must not get wrong: nothing in the browser reads or parses the PDF. It goes to the server as bytes, and the rule-based scanner runs before any model sees it (`logic/trust-and-injection.md`).

## 6. States
- Default (the frame): Paste text tab, canonical rate-hike text filled in, source link with preview, button enabled.
- Empty: placeholder "Paste the news line or the forward here", button disabled.
- Sending: form disabled, button shows a spinner and "Sending…".
- A check is already running (`409`): message above the footer, "One check is already running. Watch it here." with a link to `/shock/:shockId`. The form stays filled.
- File too big or wrong type: message under the drop zone, the file is removed, the tab stays.
- Text too long: counter in `bear-deep` with a warning icon, "Too long. Keep it under 4,000 characters."
- Network error: "We could not send it. Nothing has changed. Try again." The form stays filled and enabled.
- Offline API (`/health` failing in the shell): button disabled with the same message.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Title | none | Paste something to check | कुछ जाँचने के लिए चिपकाएँ |
| Helper | none | A news line, a WhatsApp forward, a link or a PDF. | ख़बर की लाइन, WhatsApp फ़ॉरवर्ड, लिंक या PDF. |
| Tab 1 | show textarea | Paste text | टेक्स्ट चिपकाएँ |
| Tab 2 | show URL input | Link | लिंक |
| Tab 3 | show drop zone | Upload PDF | PDF अपलोड करें |
| Label | none | What does it say? | इसमें क्या लिखा है? |
| Label | none | Where did you see it? (optional) | आपने यह कहाँ देखा? (ज़रूरी नहीं) |
| Preview note | none | Link not checked yet | लिंक अभी जाँचा नहीं गया |
| Note | none | We check it first. Nothing changes until it's confirmed. | पहले हम जाँचते हैं। पुष्टि होने तक कुछ नहीं बदलता। |
| Secondary button | close, back to `/news` | Cancel | रद्द करें |
| Primary button | `POST /api/shock` | Check & re-think | जाँचें और फिर सोचें |
| Primary, sending | none | Sending… | भेज रहे हैं… |
| 409 message | link to running check | One check is already running. Watch it here. | एक जाँच पहले से चल रही है। यहाँ देखें। |

Keyboard: focus starts in the textarea. Tab cycles inside the modal only. Escape cancels. Ctrl or Cmd + Enter submits. Arrow keys move between tabs.

## 8. Guardrails
- The promise on this screen is the note: "We check it first. Nothing changes until it's confirmed." It must be visible without scrolling in every tab.
- No forecast or portfolio number appears in the modal, so no `.gr` line is needed. The shell footer stays visible through the scrim.
- The button says "Check & re-think". It must never say "Update forecast", "Apply" or anything that suggests the item will be believed.
- Do not echo the submitted text anywhere as a headline or a fact. Until checked it is "what you sent".
- Banned words list applies (`logic/guardrails.md`).

## 9. Accessibility and projector
- `role="dialog"`, `aria-modal="true"`, labelled by the title. Focus trap, focus restore on close, background `inert`.
- Tabs use `role="tablist"` and `role="tab"` with `aria-selected`. Each tab has an icon and a word.
- Sizes: title 24px, textarea text 18px, labels 13.5px, primary button 17px in a 52px target. Close button 40px.
- Errors are text with an icon, announced through `aria-live="polite"`, never a red border alone.
- The scrim is `rgba(31,26,46,.42)`. No entrance animation longer than 150 ms, none under `prefers-reduced-motion`.

## 10. Build notes
Web, create or edit:
- `src/components/ui/Modal.tsx` (portal, scrim, focus trap)
- `src/components/news/AddItemModal.tsx`
- `src/components/shock/{ShockForm,LinkPreview}.tsx` (reused by `pages/Shock.tsx` on frame 10)
- `src/api.ts`: add `apiPostForm`
- `src/pages/NewsCheck.tsx`: render `AddItemModal` when `searchParams.get("add") === "1"`
- Strings under `shock.form.*` in `src/i18n/{en,hi}.ts`

API, create:
- `apps/api/routers/shock.py`: `POST /api/shock` using FastAPI `Form` and `UploadFile`. Save the feed row, create the shock row, start the pipeline as a background task (`agents/orchestrator.py`), return `202`.
- Add `python-multipart` to `apps/api/requirements.txt` (FastAPI needs it for form uploads).

Build order: `ShockForm` on the Market Shock page first (frame 10 is the judging path), then wrap it in the modal.

Shortcuts allowed: the Link and Upload PDF tabs can ship after Paste text. The link preview map can cover only `rbi.org.in`, `nseindia.com` and `bseindia.com`. Stub: drag and drop (a plain file input is enough).

## 11. Done when
- [ ] `/news?add=1` opens the modal over the news list. Back closes it.
- [ ] With the textarea empty the primary button is disabled. Typing 8 characters enables it.
- [ ] Submitting the rate-hike text returns `202` and the app lands on `/shock/shk_…` with the steps running.
- [ ] The browser network tab shows one multipart `POST /api/shock` with `text` and `claimed_source`.
- [ ] Submitting again while a check runs shows the "already running" message with a working link.
- [ ] A 6 MB PDF is refused with a plain message and no request is sent.
- [ ] Escape, Cancel, the close button and a scrim click all return to `/news` with focus on the page button.
- [ ] Tab never leaves the modal while it is open.
- [ ] The note "We check it first. Nothing changes until it's confirmed." is visible in all three tabs.
- [ ] In हिं the title, tabs, labels, note and both buttons are in Hindi.

## 12. Demo line
"Anyone can paste anything here, even a WhatsApp forward. Notice what the button says: check first, then re-think. Nothing we have forecast moves until the item is confirmed."
