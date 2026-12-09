# 05-receipt-sheet: Receipt drawer open on S1

Frame: screens/05-receipt-sheet.html · Route: `/research/HDFCBANK?tab=verdict&receipt=S1` · Size: 1440×900

## 1. Purpose

A first-time investor has no way to tell whether "margins are rising" is a fact or a guess. This drawer answers "where did you get that?" in one click: the exact sentence from the filing, highlighted, with the lines around it, a plain-words version, and the list of claims that lean on it.

- Requirement served: 4 (Citations: every claim links to the source document and the exact passage). It also supports 7 (Explain simply) through the "In plain words" line and 5 (the trust badge shows the source was checked).
- Scoring: citation faithfulness (20%). Judges can open any chip and compare the quote with the claim themselves. The support badges next to each claim show that a separate verifier agent already did that comparison. Explainability and UX (15%) through the plain-words line.

This frame is a state of the Research screen, not a page of its own. The verdict screen behind it is specified in `specs/04-research-verdict.md`. In this frame it is drawn simplified and sits under the scrim.

## 2. Entry and exit

Arrive:
- Click any receipt chip (`ReceiptChip`) on 03-research-team, 04-research-verdict, 12-shock-result-real, 17-explain-en or 18-explain-hi. The chip sets `?receipt=<label>` on the current URL. On pages that are not Research, the chip links to `/research/:ticker?tab=verdict&receipt=<label>`.
- Deep link: opening `/research/HDFCBANK?tab=verdict&receipt=S1` directly renders the page with the drawer already open.

Leave:
- Close button, Esc, or a click on the scrim: remove `receipt` from the URL (use `navigate(..., { replace: true })`), back to 04-research-verdict (or 03 if `tab=team`). Focus returns to the chip that opened it.
- "Open the full document": `/sources/src_hdfcbank_q2fy27?ticker=HDFCBANK&receipt=S1` (06-source-viewer).
- "Open on nseindia.com": `source.url` in a new tab (`target="_blank" rel="noopener noreferrer"`).
- "Next: S2" and "Previous": swap `?receipt=` to the neighbouring label. The drawer stays open and its content swaps in place.
- Click a claim row in "Used in 3 answers": close the drawer, switch to `tab=team`, scroll to that claim (`#c_05`) and flash it for 1.5 s.

## 3. Layout and components

The page behind is unchanged from 04. The drawer is rendered by `Research.tsx` whenever `receipt` is in the query string.

Overlay (in a portal on `document.body`):
- `.scrim` over the full 1440×900 frame, including sidebar and top bar.
- `ReceiptDrawer` (`apps/web/src/components/research/ReceiptDrawer.tsx`), built on `Sheet` (`apps/web/src/components/ui/Sheet.tsx`) with `side="right"`, `width={480}`, full height, left corners 28px, white. Props: `receipt: Receipt`, `claims: Claim[]` (already filtered to those citing this label), `index: number`, `total: number`, `onClose()`, `onPrev()`, `onNext()`, `ticker: string`.

Inside the drawer, top to bottom (padding 24px sides, 20px top and bottom, column flex, actions pinned to the bottom with `mt-auto`):

| # | Region | Height | Content |
|---|---|---|---|
| 1 | Head row | 40 | pill "RECEIPT · S1" (`bg-dost-soft text-dost-deep`), `TrustBadge` (`components/ui/TrustBadge.tsx`, `trust="verified"`, `label="Official source"`), close button 40×40 |
| 2 | Title | 29 | `source.title`: "HDFC Bank, Q2 FY27 results", 23px extra bold, `id="rc-title"` |
| 3 | Meta line | 18 | "NSE filing · 18 Oct 2026 · page 4 · nseindia.com", 13px muted |
| 4 | Passage box | about 215 | label "THE EXACT LINE, PAGE 4", then `PassageQuote` (`components/research/PassageQuote.tsx`, props `text`, `quoteStart`, `quoteEnd`): text before the quote in muted, the quote in `<mark class="hl">`, text after in muted. 15px, line height 1.7 |
| 5 | Plain words | about 66 | `bg-dost-soft` box: bold "In plain words:" + `receipt.plain[lang]` |
| 6 | Claims | about 215 | heading "Used in 3 answers" + muted "checked again by a separate agent"; one row per claim: avatar (`AgentAvatar`, or a search icon for `agent="research"`), speaker line ("Bull said"), claim text 14px, `SupportBadge` on the right |
| 7 | Actions | 104 | `btn-pri` "Open the full document →" (48px), `btn-sec` "Open on nseindia.com ↗" (44px) |
| 8 | Pager | 49 | "Previous" (disabled on the first), "Receipt 1 of 6", "Next: S2" |

Total is about 810px of the 860px available, so one more claim row (55px) still fits. With 5 or more claims the claims list alone scrolls (`max-height` on the list, never the whole drawer).

On the page behind, the chip for the open receipt gets `.rc.on` (indigo border and ring) and `aria-expanded="true"`. `ReceiptChip` props: `label`, `text`, `active`, `isNew`, `onOpen`.

## 4. Data

No new request in the normal case. Everything comes from the `Research` object the page already holds from `GET /api/research/{ticker}` (api-contract.md, endpoint 7), fetched once on page load through `useApi`.

| UI | Field |
|---|---|
| "RECEIPT · S1" | `receipt.label` |
| Trust badge | `receipt.source.trust` + `receipt.source.kind` (see Logic step 3) |
| Title | `receipt.source.title` |
| Meta line | kind label from `source.kind` ("filing" → "NSE filing") · `source.published_at` as `d MMM yyyy` · "page " + `passage.page` (omit when `null`) · `source.domain` |
| Passage | `passage.text` split at `passage.quote_start` and `passage.quote_end` |
| Plain words | `receipt.plain[lang]` |
| "Used in 3 answers" | `receipt.used_in` for the count; rows are `research.claims.concat(research.findings)` filtered by `claim.receipts.includes(label)` and `support !== "cut"` |
| Row speaker | `claim.agent` ("research" → "Research found", "bull" → "Bull said") |
| Row badge | `claim.support` |
| "Open on nseindia.com" | `source.url` and `source.domain` |
| "Receipt 1 of 6" | index of the label in `research.receipts`, and its length |
| "Open the full document" target | `source.id` |

Prefetch: when the drawer opens, fire `GET /api/sources/{source_id}` (endpoint 8) in the background and keep it in the `useApi` cache so 06 opens instantly. A failed prefetch is silent.

## 5. Logic

1. `Research.tsx` reads `receipt` from `useSearchParams()`. Find `research.receipts.find(r => r.label === receipt)`.
2. If the label is not found (old link, typo), drop the param and show the toast "That receipt is not part of this research." Do not render an empty drawer.
3. Badge label: `trust === "verified"` and `kind` is `filing` or `rbi` → "Official source". `verified` and any other kind → "Checked & true". Sources with any other trust value never become receipts (the pipeline refuses them, see `logic/trust-and-injection.md`), so if one shows up, render the matching `TrustBadge` and log a console warning.
4. Highlight: `before = text.slice(0, quote_start)`, `quote = text.slice(quote_start, quote_end)`, `after = text.slice(quote_end)`. Render the three parts as text nodes, never as HTML: document text is data and may contain markup. If `quote !== passage.quote`, the offsets are wrong: fall back to `text.indexOf(passage.quote)`, and if that is `-1`, show the quote alone with the note "Shown without the lines around it."
5. Claims: `used_in` on the receipt and the filtered list must agree. If they differ, trust the filtered list and show its length. Cut claims never appear, because a cut claim has `receipts: []` by contract (`logic/citations.md`).
6. Order of claim rows: research findings first, then turns in debate order (Bull, Bear, Skeptic, Judge).
7. Prev and next walk `research.receipts` in label order (S1, S2, ... S7). No wrap-around: "Previous" is disabled on the first and "Next" on the last.
8. Receipts added by a shock (`is_new`) show a coral "New" pill after the label pill.
9. The verifier's work is not repeated here. The drawer only displays `claim.support`. Rules for supported, reworded, opinion and cut are in `logic/citations.md`.

## 6. States

- Loading: the page is still fetching `Research`. The drawer opens at once with `Skeleton` bars for title, meta, three passage lines and two claim rows. The label pill "RECEIPT · S1" shows immediately, since it comes from the URL.
- Unknown label: no drawer, toast (Logic step 2).
- No page number (`passage.page === null`, for RBI web pages, news, prices): the meta line drops the page part and the passage label reads "THE EXACT LINE".
- Prices receipt (S5, `kind="prices"`): the passage box shows the computed line ("HDFCBANK 20-day return +2.1% vs NIFTY 50 +1.4%") all highlighted, with the note "Worked out from NSE closing prices, 10 Nov to 9 Dec 2026." "Open the full document" still goes to 06, which shows the price table.
- No URL (`source.url === null`, user uploads): hide the external button.
- One claim: heading reads "Used in 1 answer". Zero claims (possible when the only citing claim was reworded away): heading "Kept as background. No published answer uses it."
- Research is stale (`research.status === "stale"`): a thin amber line under the head row, "From run #7. A newer run is in progress."
- Offline or API down: the drawer still works from memory. Only the 06 link can fail, and 06 handles that itself.

## 7. Interactions and copy

| Control | Action | EN | HI |
|---|---|---|---|
| Label pill | none | RECEIPT · S1 | रसीद · S1 |
| Trust badge | none | Official source | आधिकारिक स्रोत |
| Passage label | none | The exact line, page 4 | हूबहू पंक्ति, पेज 4 |
| Plain words | none | In plain words: the bank earns a little more on each loan than it did 3 months ago. | आसान शब्दों में: बैंक हर लोन पर 3 महीने पहले से थोड़ा ज़्यादा कमा रहा है। |
| Claims heading | none | Used in 3 answers | 3 जवाबों में इस्तेमाल |
| Claims note | none | checked again by a separate agent | एक अलग एजेंट ने दोबारा जाँचा |
| Speaker lines | none | Research found / Bull said / Bear said / Skeptic said / Judge said | रिसर्च में मिला / बुल ने कहा / बेयर ने कहा / स्केप्टिक ने कहा / जज ने कहा |
| Support badges | none | Checked / Reworded / Opinion / Cut, no source | जाँचा हुआ / दोबारा लिखा / राय / हटाया, स्रोत नहीं |
| Primary button | go to 06 | Open the full document | पूरा दस्तावेज़ खोलें |
| Secondary button | new tab | Open on nseindia.com | nseindia.com पर खोलें |
| Pager | swap receipt | Previous · Receipt 1 of 6 · Next: S2 | पिछली · रसीद 6 में से 1 · अगली: S2 |
| Close | close drawer | aria-label "Close receipt" | aria-label "रसीद बंद करें" |

The quoted passage is never translated. In Hindi mode the passage stays in its original language and only the plain-words line and the labels switch.

Keyboard: Esc closes. Left and right arrow keys move to the previous and next receipt. Tab stays inside the drawer.

## 8. Guardrails

- The drawer shows no forecast or portfolio number, so it carries no guardrail line of its own. The page behind keeps its `.gr` line next to the 62 out of 100, and the shell footer stays visible at the bottom left of the frame.
- The plain-words line describes what the document says. It must not add a view on the stock. "The bank earns a little more on each loan" is fine. "This is good news for the share" is not.
- Never show a receipt drawer for a source with trust `rejected` or `injection`.
- Words that must not appear: "buy", "sell", "target price", "guaranteed", "sure shot".
- The external link leaves our site. It opens in a new tab and carries no user data in the URL.

## 9. Accessibility and projector

- `role="dialog"`, `aria-modal="true"`, `aria-labelledby="rc-title"`. Focus moves to the close button on open, is trapped while open, and returns to the chip on close.
- The highlight is a yellow marker behind ink-coloured text (contrast above 12:1). The quote is also marked up as `<mark>`, so screen readers announce it and the meaning does not rest on colour.
- Trust and support badges always carry an icon and a word.
- Sizes: passage 15px, plain words 15px, claims 14px, title 23px, buttons 48px and 44px tall. Readable from the back of a room.
- Motion: slide in from the right over 250 ms, scrim fade 200 ms. With `prefers-reduced-motion` both are instant.
- The chip behind shows `.rc.on` and `aria-expanded="true"` so the link between chip and drawer is clear.

## 10. Build notes

Create (web):
- `apps/web/src/components/ui/Sheet.tsx`: portal, scrim, focus trap, Esc, `side: "right" | "bottom"`. The mobile pass reuses it with `side="bottom"`.
- `apps/web/src/components/research/ReceiptDrawer.tsx` and `PassageQuote.tsx`.
- `apps/web/src/components/ui/ReceiptChip.tsx`, `TrustBadge.tsx`, `SupportBadge.tsx` (shared, see spec 00).

Edit (web): `apps/web/src/pages/Research.tsx` to read `?receipt=` and render the drawer. Add the strings to `src/i18n/en.ts` and `hi.ts`.

API: nothing new. `routers/research.py` must fill `receipts[].passage.quote_start` and `quote_end` and `receipts[].used_in`. `citations/store.py` owns the passage ids. `citations/verifier.py` guarantees `quote` is an exact substring of `text`, otherwise the claim is cut before publishing.

Build order: `Sheet` → `PassageQuote` → `ReceiptDrawer` → URL wiring in `Research.tsx` → prev and next → prefetch.

Shortcuts allowed: skip the prefetch, skip arrow-key navigation, skip the scroll-and-flash on claim click (plain close is fine). Do not skip: the exact-substring highlight, the deep link, Esc to close.

## 11. Done when

- [ ] Clicking the "Q2 results, p.4" chip on the verdict tab opens the drawer and the URL gains `&receipt=S1`.
- [ ] Reloading that URL shows the drawer open on first paint.
- [ ] The highlighted text reads exactly "Net interest margin stood at 3.46% on total assets, compared with 3.40% in the previous quarter." with muted text before and after it.
- [ ] The badge reads "Official source" with a tick. The meta line reads "NSE filing · 18 Oct 2026 · page 4 · nseindia.com".
- [ ] "Used in 3 answers" lists three rows (Research found, Bull said, Bear said), each with a "Checked" badge.
- [ ] "Next: S2" swaps the content to the bad-loans passage on page 7 and the pager reads "Receipt 2 of 6". "Previous" is disabled on S1.
- [ ] Esc, the close button and a click on the scrim each close the drawer and remove `receipt` from the URL. Focus is back on the chip.
- [ ] "Open the full document" lands on `/sources/src_hdfcbank_q2fy27` with S1 in focus.
- [ ] `?receipt=S99` shows the toast and no drawer.
- [ ] With the language set to हिं, labels and the plain-words line are in Hindi and the passage is unchanged.
- [ ] Nothing in the drawer scrolls at 1440×900 for S1 to S6.

## 12. Demo line

"Every sentence our agents say carries a receipt. Click one and you see the exact line from the filing, highlighted, plus every claim that leans on it. A separate checker agent has already re-read each one."
