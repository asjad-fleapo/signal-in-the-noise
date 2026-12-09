# 06-source-viewer: Full document view

Frame: screens/06-source-viewer.html · Route: `/sources/src_hdfcbank_q2fy27` (optional `?ticker=HDFCBANK&receipt=S1`) · Size: 1440×900

## 1. Purpose

The receipt drawer (05) shows one sentence. A doubtful reader, or a judge scoring citations, wants to see that sentence in its place: on a real page of a real document, with what came before and after. This screen shows the document as we stored it, with every passage we quoted marked, and it lists every claim that depends on it.

- Requirement served: 4 (Citations: source document plus exact passage). Also 5 (the trust badge and its reason show why we accepted this document) and 1 (Research: this is the raw material).
- Scoring: citation faithfulness (20%). The viewer makes the check auditable in three ways: the quote sits in context, the fingerprint (sha256) proves the stored copy has not changed since we fetched it, and the support summary counts how the verifier judged every claim against this document. Engineering (10%): shows a real source store, not links pasted into prose.

## 2. Entry and exit

Arrive:
- "Open the full document" in the receipt drawer (05-receipt-sheet). Carries `?ticker=HDFCBANK&receipt=S1`, so S1 is in focus.
- "See the document" on a feed item on 08-news-check (verified items only).
- A receipt on 12-shock-result-real (new S7) → drawer → here.
- Direct link. Without query params the first cited passage is in focus.

Leave:
- Back button (top left) and "See them in the research": `/research/HDFCBANK?tab=team` (03-research-team). The back button uses `navigate(-1)` when there is history, else the research link.
- A claim row in "Used in 3 answers": `/research/HDFCBANK?tab=team#c_05` (03), scrolled to that claim.
- "Open original on nseindia.com": `source.url`, new tab.
- No other exits. The sidebar keeps Research active (`data-active="research"`).

## 3. Layout and components

Page: `apps/web/src/pages/SourceViewer.tsx`. Main area 1160×768.

Header row (56px): back button (40px round), eyebrow "SOURCE · NSE FILING · BACK TO HDFC BANK RESEARCH", title `source.title` at 26px. On the right a one-line hint with an info icon: "Yellow lines are the exact words we used. Pages with a ● dot hold one."

Body: two columns, 744px and 400px, gap 16px, height 696px.

Left: `DocumentPane` (`apps/web/src/components/sources/DocumentPane.tsx`), a card with two parts.

1. `PageNavigator` (`components/sources/PageNavigator.tsx`, 52px). Props: `pages: number` (18), `citedPages: number[]` ([4, 7]), `current: number`, `highlightIndex`, `highlightTotal`, `onPage(n)`, `onPrevHighlight()`, `onNextHighlight()`.
   - "Page 4 of 18".
   - A strip of 18 page ticks. Plain pages are small grey ticks (14×22) and are not buttons. Pages with a highlight are larger buttons (26×28) with a yellow dot at the top right corner. The current one is filled indigo, the others have an indigo outline.
   - Right side: previous-highlight button, "Highlight 1 of 2", next-highlight button.
2. The desk (644px, background `#F3EFE6`, scrolls vertically in the real app). It holds `PaperPage` components (`components/sources/PaperPage.tsx`, props `page: number`, `runningHead: string`, `blocks`, `focusLabel?: string`). A paper page is white with a hairline border, a soft shadow, a serif face (Georgia) at 13.5px with 21px lines, and a wide left margin (76px) where the receipt tags sit.
   - Running head: publisher line on the left, page number on the right.
   - Each block is a heading or a paragraph. A cited block renders its quote range inside `<mark class="hl">` and shows a `MarginTag` in the left margin with the label ("S1"). The tag in focus is solid indigo and its mark has an indigo ring. Other tags are outlined.
   - Pages with no cited block are folded into one dashed row: "Pages 5 and 6 are folded: we quoted nothing from them. Show them". Clicking it unfolds those pages.
   - In the static frame page 7 is cut off at the bottom with a fade and a pill, "Page 7 carries on. The real app scrolls here." The pill is a design note. Do not build it.

Right rail (400px, column, gap 12px):

1. `SourceMetaCard` (`components/sources/SourceMetaCard.tsx`, prop `source: Source`, about 230px). Title "About this document", `TrustBadge` at the right ("Checked & true"), one reason line ("Why we trust it: ..."), then a definition list: Publisher, Published, Pages, We fetched it, Fingerprint (short sha256 in monospace plus a copy button).
2. `UsedInList` (`components/sources/UsedInList.tsx`, props `items`, `focusLabel`, `onFocus(label)`, about 245px). Heading "Used in 3 answers" with a pill "S1 · page 4". One row per claim: avatar, "HDFC Bank · Bull said", claim text, `SupportBadge`. Footer: link "See them in the research →" on the left, and on the right a switch to the other receipt, "S2 · page 7: 2 more".
3. `SupportSummaryCard` (`components/sources/SupportSummaryCard.tsx`, prop `support: SupportSummary`, about 125px). Title "Does it back what we said?", line "5 claims lean on this document. Each was re-read.", a stacked bar, three count badges (Checked, Reworded, Cut, no source).
4. `btn-sec` "Open original on nseindia.com ↗" (44px), pinned to the bottom of the rail.

## 4. Data

One request on load: `GET /api/sources/{source_id}` (api-contract.md, endpoint 8), through `useApi`. Cache it for the session keyed by id. A stored source never changes, which is why it has a fingerprint. No polling, no SSE.

| UI | Field |
|---|---|
| Title | `source.title` |
| Eyebrow kind | `source.kind`: filing → "NSE filing", rbi → "RBI release", news → "News", prices → "NSE prices", transcript → "Call transcript", user → "Added by you" |
| Trust badge and reason | `source.trust`, `source.trust_reason` |
| Publisher | `source.publisher` |
| Published | `source.published_at` |
| Pages | `source.pages`, plus "highlights on 4 and 7" from the pages that have a block with `cited: true` |
| We fetched it | `source.fetched_at`, shown in IST |
| Fingerprint | `source.sha256`: first 8 and last 8 hex characters with "…" between. The copy button copies all 64 |
| Paper pages | `pages[]`: `page`, and each `blocks[]`: `text`, `cited`, `quote_start`, `quote_end`, `labels` |
| Margin tag | `blocks[].labels` (["S1"]) |
| Page ticks | 1 to `source.pages`. Highlight markers from cited blocks |
| "Highlight 1 of 2" | position of the focused block in the list of cited blocks, in page order |
| Used-in rows | `used_in[]`: `ticker`, `claim_id`, `claim_text`, `support`, `label` |
| Support summary | `support.total`, `.supported`, `.reworded`, `.cut` |
| Open original | `source.url`, `source.domain` |

Used here but not in the contract yet (see the final report):
- `used_in[].agent` to print "Bull said" without loading the research document. Until it exists, print only the company name.
- `blocks[].kind: "heading" | "para"` so headings can be bold. Until it exists, treat a block of 60 characters or fewer with no full stop as a heading.

## 5. Logic

1. Focus label: `receipt` from the query string. If it is missing, or no block carries that label, use the first cited block. Keep the focus in the URL (`setSearchParams`, replace) so the view can be shared.
2. On load and on focus change, scroll the desk so the focused block sits about 120px below the top of the pane (`scrollIntoView({ block: "center" })` is good enough).
3. The API returns only pages with a cited passage plus one page either side. For this document that is pages 3 to 8. Fold rule: a returned page with no cited block starts folded. Consecutive folded pages merge into one row. Pages the API did not return appear only as grey ticks in the navigator. Clicking one shows the tooltip "We did not store this page. Open the original to read it."
4. Rendering text: split `block.text` at `quote_start` and `quote_end` and wrap the middle in `<mark>`. Render as text nodes only. Never use `dangerouslySetInnerHTML` on document text. Documents are data, never instructions (`logic/trust-and-injection.md`).
5. "Current page" in the navigator is the page whose top edge is nearest the top of the desk while scrolling (an `IntersectionObserver` on each `PaperPage`).
6. Next and previous highlight step through cited blocks in page order and update the focus. No wrap-around.
7. Used-in list: filter `used_in` by `label === focusLabel`. The heading count is the length of that list. The switch at the bottom right offers the other labels with their counts. Clicking it changes the focus, which scrolls the document. If `ticker` is in the query, show that ticker's claims first.
8. Support summary counts every claim in `used_in` across all labels, not only the focused one: 3 for S1 plus 2 for S2 gives 5. Opinions never cite a source, so `support.opinion` is always 0 here and no Opinion badge is shown. The bar is green for supported, indigo for reworded, red for cut, in that order, with widths in proportion.
9. Labels (S1, S2) are per research document. If two tickers cite the same passage under different labels, the margin tag shows the label for the `ticker` in the query, or the first label otherwise.
10. Fingerprint: `sha256` is computed once by `citations/store.py` over the stored bytes at fetch time (`logic/citations.md`). The UI only displays it.

## 6. States

- Loading: header with a `Skeleton` title. The desk shows one paper page of grey bars. The rail shows three skeleton cards.
- Not found (`404`): `StateCard`, "We don't have that document. It may be from an older run." with the button "Back to research".
- Error or API down: `StateCard`, "Couldn't load this document. Your research is still safe." with "Try again". See spec 20.
- No pages (`source.pages === null`, such as an RBI web page or a news article): the navigator shows "Web page" with no ticks, there is one long paper sheet, and the highlight stepper still works.
- Prices source (`kind="prices"`): the paper shows a 20-row table of closes for the stock and the NIFTY 50 with the computed line highlighted. Publisher reads "NSE (delayed, via yfinance)".
- Quarantined or rejected source (`trust` is `injection` or `rejected`): no document body. Show only the meta card with the matching badge and reason, and the line "We don't show or use this document." It links to 08-news-check.
- Zero back-links: the used-in card reads "No published answer uses this document yet." and the summary card is hidden.
- Many highlights (more than 6 pages): the tick strip still shows all pages. Above 40 pages, show only pages with highlights plus first and last, with "…" between.
- Long claim text: clamp at 2 lines in the rail.
- No URL (`source.url === null`): hide the open-original button.

## 7. Interactions and copy

| Control | Action | EN | HI |
|---|---|---|---|
| Back | history back, or the research link | aria-label "Back to HDFC Bank research" | "HDFC बैंक रिसर्च पर वापस" |
| Hint | none | Yellow lines are the exact words we used. Pages with a dot hold one. | पीली पंक्तियाँ वही शब्द हैं जो हमने इस्तेमाल किए। बिंदी वाले पेजों पर ऐसी पंक्ति है। |
| Page label | none | Page 4 of 18 | पेज 18 में से 4 |
| Highlight stepper | move focus | Highlight 1 of 2 | हाइलाइट 2 में से 1 |
| Folded pages | unfold | Pages 5 and 6 are folded: we quoted nothing from them. Show them | पेज 5 और 6 मुड़े हैं: इनसे हमने कुछ नहीं लिया। दिखाएँ |
| Meta title | none | About this document | इस दस्तावेज़ के बारे में |
| Trust badge | none | Checked & true | जाँचा हुआ, सही |
| Reason lead | none | Why we trust it: | हम क्यों मानते हैं: |
| Meta labels | none | Publisher · Published · Pages · We fetched it · Fingerprint | प्रकाशक · प्रकाशित · पेज · हमने कब लिया · फ़िंगरप्रिंट |
| Copy fingerprint | copy, toast "Fingerprint copied" | aria-label "Copy the full sha256 fingerprint" | "पूरा sha256 फ़िंगरप्रिंट कॉपी करें" |
| Used-in heading | none | Used in 3 answers | 3 जवाबों में इस्तेमाल |
| Research link | go to 03 | See them in the research | रिसर्च में देखें |
| Receipt switch | change focus | S2 · page 7: 2 more | S2 · पेज 7: 2 और |
| Summary title | none | Does it back what we said? | क्या यह हमारी बात का साथ देता है? |
| Summary line | none | 5 claims lean on this document. Each was re-read. | 5 दावे इस दस्तावेज़ पर टिके हैं। हर एक दोबारा पढ़ा गया। |
| Open original | new tab | Open original on nseindia.com | मूल दस्तावेज़ nseindia.com पर खोलें |

Document text is never translated. Keyboard: `j` and `k` (or `n` and `p`) step through highlights. Page-tick buttons are focusable with Tab and act on Enter.

## 8. Guardrails

- No forecast or portfolio number appears on this screen, so there is no inline guardrail line. The shell footer stays.
- We show the stored extract, not a full mirror of the filing. The hint and the open-original button make that clear. Do not claim the view is the complete document.
- Never render document text as HTML and never run anything found in a document. A document flagged by the injection scanner is never displayed here (see States).
- Claim text in the rail is our agents' wording. It keeps its support badge, so a reader can always tell our words from the source's words.
- Words that must not appear in our own copy: "buy", "sell", "target price", "guaranteed", "sure shot". Source text is shown as written, whatever it says.

## 9. Accessibility and projector

- Paper text is 13.5px serif on white with 21px lines. Rail text is 13px or larger. Title 26px.
- Each `PaperPage` is an `<article aria-label="Page 4">`. Highlights are real `<mark>` elements. Margin tags have `aria-label="Receipt S1"`.
- Never colour alone: the focused highlight has a ring and a solid tag (a shape difference from the outlined ones), page ticks with highlights are bigger and carry a dot, and every badge has an icon and a word.
- Page ticks that are buttons have labels such as "Page 7, holds receipt S2". The current one has `aria-current="page"`.
- The desk is a scroll region with `tabindex="0"` and `aria-label="Document"`, so the keyboard can scroll it.
- Reduced motion: no smooth scrolling. Jump straight to the highlight.

## 10. Build notes

Create (web): `pages/SourceViewer.tsx`, and in `components/sources/`: `DocumentPane.tsx`, `PageNavigator.tsx`, `PaperPage.tsx`, `MarginTag.tsx`, `SourceMetaCard.tsx`, `UsedInList.tsx`, `SupportSummaryCard.tsx`. Reuse `ui/TrustBadge`, `ui/SupportBadge`, `ui/AgentAvatar`, `ui/Skeleton`, `ui/StateCard`, `ui/Toast`. Register the route `/sources/:sourceId` in `main.tsx`. Add the `.paper` styles from the frame's extra `<style>` block to `index.css`.

Create (api): `routers/sources.py` with `GET /api/sources/{source_id}`. It reads `sources` and `passages` from `store/db.py`, groups passages into pages and blocks, marks the cited ones, and joins claims from the latest `research` rows for `used_in` and `support`. `citations/chunker.py` must keep page numbers when it splits PDFs. `citations/store.py` computes `sha256`.

Build order: endpoint with the bundled HDFC filing → `PaperPage` with highlights → rail cards → navigator and focus → folding.

Shortcuts allowed: ship without folding (render all returned pages), without the intersection observer (set the current page on click only), without `j` and `k` keys, and with the heading guess instead of `blocks[].kind`. For the demo it is enough that the HDFC Bank filing, the RBI statement and the RBI press release (S7) render well. Other kinds can use the single-sheet layout.

Do not skip: exact highlight offsets, the trust badge with its reason, working back-links, text-only rendering.

## 11. Done when

- [ ] Opening the full document from receipt S1 lands on `/sources/src_hdfcbank_q2fy27` with the page 4 highlight in view and ringed.
- [ ] Page 4 shows "Net interest margin stood at 3.46% on total assets, compared with 3.40% in the previous quarter." in yellow with an "S1" tag in the margin. Page 7 shows the 1.29% bad-loans line with an "S2" tag.
- [ ] The navigator reads "Page 4 of 18", pages 4 and 7 are the only ticks with a dot, and "Highlight 1 of 2" moves to S2 on next.
- [ ] The meta card shows Publisher, Published 18 Oct 2026, Pages 18, the fetch time in IST and a short sha256. The copy button puts the 64-character hash on the clipboard.
- [ ] The badge reads "Checked & true" with a reason sentence under it.
- [ ] "Used in 3 answers" lists three claims for S1, each with a Checked badge. Switching to S2 lists two.
- [ ] Clicking a claim opens the research Team tab scrolled to that claim.
- [ ] The summary reads 5 claims, 5 Checked, 0 Reworded, 0 Cut.
- [ ] "Open original on nseindia.com" opens the exchange page in a new tab.
- [ ] A made-up id shows the not-found card, not a blank page.
- [ ] A test document containing `<b>` or `<script>` shows the tags as plain characters.

## 12. Demo line

"This is the filing itself, as we stored it, with a fingerprint. The yellow lines are the only words we are allowed to quote, and on the right is every claim that leans on this document and how our checker scored it."
