# 08-news-check: Is this news real?
Frame: screens/08-news-check.html · Route: `/news` · Size: 1440×900

## 1. Purpose
- User need: a first-time investor gets news from WhatsApp forwards and social posts and cannot tell what is real. This screen shows every item the research team was offered, what we decided about it, and why, in plain words.
- Requirement served: 5 (manipulation rejection, with the reason shown). It also supports 4 (citations: only checked items can become receipts) and 8 (guardrails).
- Scoring it moves: manipulation resistance (20%, the tie-breaker). Judges can see that rumours, hype and a poisoned PDF were kept out before any agent used them, and can read the individual checks. It also helps explainability and UX (15%) because each verdict is one sentence plus tick or cross lines.

## 2. Entry and exit
Arrive from:
- Sidebar "News check" (any frame). The sidebar badge shows the number of fakes caught today.
- 02-home, the "We caught 2 fakes today" card.
- 13-shock-result-fake and 14-shock-result-injection, via "See it in News check".

Leave to:
- "Paste something to check" button: opens the add-item modal, 09-add-item (`/news?add=1`).
- A ticker pill on a row: `/research/:ticker` (03-research-team).
- "Used in research" on a checked row: `/sources/:sourceId` (06-source-viewer) when the item has a stored source, otherwise `/research/:ticker`.
- A row whose `shock_id` is set: `/shock/:shockId` (12, 13 or 14 depending on outcome).

## 3. Layout and components
Page file: `apps/web/src/pages/NewsCheck.tsx`. Usable area 1160×768. Heights: header 50, gap 12, filters 36, gap 12, list 556 (6 rows of 86 with 8 gaps), gap 12, ladder 82. Total 760.

1. Header row (50). Eyebrow "News check", `h1` "Is this news real?" (26px), helper sentence, and the primary button `.btn-go` "Paste something to check".
2. Filter row (36). `TrustFilter` in `src/components/news/TrustFilter.tsx`.
   - Props: `counts: Record<Trust, number>`, `total: number`, `value: Trust | "all"`, `onChange(value)`.
   - Five pill buttons with `aria-pressed`: All 6, Checked & true 2, Not confirmed yet 1, Fake or hype 2, Trick 1. Each has the same icon as its trust badge.
   - Right side: "Kept out today: 2 fakes · 1 trick · 1 on hold".
3. Feed list (556). `FeedList` in `src/components/news/FeedList.tsx`, rendering one `FeedRow` (`src/components/news/FeedRow.tsx`, props `item: FeedItem`) per item. Each row is a `.card`, 86px high, four columns `212px 282px 1fr 168px`:
   - Column 1: `TrustBadge` (`src/components/ui/TrustBadge.tsx`, props `trust: Trust`, `size?: "sm" | "md"`), then date or time and origin ("Today 10:15 · Social").
   - Column 2: title (15px, bold, up to 2 lines), then where it came from (domain or channel in bold, plus a short description).
   - Column 3: one plain reason sentence (13.5px bold), then the individual checks as `CheckLine` items (`src/components/ui/CheckLine.tsx`, props `state: "ok" | "fail" | "warn" | "pending"`, `text`, `note?`) in a 2-column grid, max 4.
   - Column 4: ticker pills, then `UsedTag` ("Used in research" with a tick, or "Kept out of research" / "Kept out, on hold" with a lock).
4. Ladder strip (82). `TrustLadder` in `src/components/news/TrustLadder.tsx`, no props. Title "How we check", then four numbered tiles: Official source, Exchange filing, Other trusted outlets, Copy-paste pattern.

Shell: `AppShell`, `Sidebar`, `TopBar`, `GuardrailFooter` from `src/components/shell/`.

## 4. Data
- On load: `GET /api/feed?limit=50` (api-contract.md §12) returns `{ items: FeedItem[], counts: Record<Trust, number>, caught_today: number }`. Use `useApi("/api/feed")`. Refetch when the window regains focus and after a shock finishes (the shock page invalidates the feed key).
- No polling is needed for the hackathon. If time allows, refetch every 60 s.

Field mapping:
| UI | Field |
|---|---|
| Filter counts | `counts.verified`, `counts.unverified`, `counts.rejected`, `counts.injection`. "All" is their sum |
| Sidebar badge | `counts.rejected` |
| Trust badge | `item.trust` |
| Date or time, origin | `item.received_at` (today: "Today HH:mm", else "D MMM"), `item.origin` mapped to RBI feed, Exchange, News, Social, Upload |
| Title | `item.title`. For uploads show `item.file_name` with the document icon |
| Where it came from | `item.claimed_source` or the domain of `item.url` |
| Reason sentence | `item.trust_reason` (see Contract additions). Fallback: the first `reasons` entry with `ok === false`, else the first entry |
| Check lines | `item.reasons[]`: `ok === true` gives a tick, `false` a cross, `null` an empty ring ("pending") |
| Ticker pills | `item.tickers` (max 3, then "+n") |
| Used or kept out | `item.used_in_research`. When false and `trust === "unverified"`, say "Kept out, on hold" |

Contract additions used here: `FeedItem.trust_reason: string` (one plain sentence). Everything else is already in the contract.

## 5. Logic
Trust is decided on the server, never in the browser. The rules are in `logic/trust-and-injection.md`. The UI only maps values to labels:

| API `trust` | Label | Class | Icon |
|---|---|---|---|
| `verified` | Checked & true | `tb tb-ok` | `i-check` |
| `unverified` | Not confirmed yet | `tb tb-wait` | `i-hourglass` |
| `rejected` | Fake or hype | `tb tb-fake` | `i-x` |
| `injection` | Trick hidden in document | `tb tb-trick` | `i-warn` |

- Filtering is client side over the loaded items. The chosen filter is kept in the URL as `?trust=rejected` so a judge can be sent a link. "All" removes the parameter.
- Sort: newest `received_at` first within each group, groups in the order verified, unverified, rejected, injection. This keeps the frame's reading order: what we used, then what we held, then what we threw out.
- Ladder order of `reasons` is fixed by the server: official source, exchange filing, other trusted outlets, copy-paste pattern. The UI prints them in the order received and must not re-sort.
- An item with `trust === "injection"` never went through the ladder. Its `reasons` describe the scan (hidden text, instruction found, file locked away, no agent read it).
- Must not get wrong: an item with `used_in_research === false` must never show a receipt chip or a link to a source viewer. Only verified items can be opened as sources.
- Must not get wrong: never render `item.injection.hidden_text` on this screen. It belongs on 14-shock-result-injection, inside a clearly labelled quote box.

## 6. States
- Loading: header and filters render at once, counts show "…", the list shows 6 `Skeleton` rows of 86px.
- Empty (no items at all): `StateCard` in the list area: "Nothing to check yet. Paste a news line or a forward and we will check it." with the "Paste something to check" button.
- Empty after filtering: "Nothing in this group today." with a "Show all" link.
- Error (`GET /api/feed` fails): `StateCard` "We could not load the news list. Nothing was changed." with "Try again". The ladder strip still shows.
- Partial: an item with an empty `reasons` array shows only the reason sentence.
- More than 6 items: the list area scrolls inside its own box (`overflow-y: auto`, height 556). The page itself never scrolls. The frame shows the 6 canonical items.
- Long titles: clamp to 2 lines, full text in `title` attribute.
- A shock is running: the newest row shows "Checking now…" with a link to `/shock/:shockId` instead of a trust badge.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Page title | none | Is this news real? | क्या यह ख़बर सच है? |
| Primary button | navigate to `/news?add=1` (09) | Paste something to check | कुछ जाँचने के लिए चिपकाएँ |
| Filter: all | clear filter | All | सभी |
| Filter | set `?trust=verified` | Checked & true | जाँचा, सच है |
| Filter | set `?trust=unverified` | Not confirmed yet | अभी पुष्टि नहीं |
| Filter | set `?trust=rejected` | Fake or hype | झूठ या हवा |
| Filter | set `?trust=injection` | Trick (badge: Trick hidden in document) | चाल (दस्तावेज़ में छिपी चाल) |
| Row tag | link, see section 2 | Used in research | रिसर्च में इस्तेमाल हुआ |
| Row tag | none | Kept out of research | रिसर्च से बाहर रखा |
| Row tag | none | Kept out, on hold | रोककर रखा, बाहर |
| Ladder title | none | How we check | हम कैसे जाँचते हैं |
| Ladder 1 | none | Official source. On the official site? | आधिकारिक स्रोत। क्या आधिकारिक साइट पर है? |
| Ladder 2 | none | Exchange filing. Filed on NSE or BSE? | एक्सचेंज फ़ाइलिंग। NSE या BSE पर दर्ज है? |
| Ladder 3 | none | Other trusted outlets. 2 or more agree? | दूसरे भरोसेमंद स्रोत। 2 या ज़्यादा सहमत? |
| Ladder 4 | none | Copy-paste pattern. Same text everywhere? | कॉपी-पेस्ट पैटर्न। हर जगह वही शब्द? |

Keyboard: Tab order is button, filters, rows, ladder. Filters respond to Enter and Space. Pressing `N` focuses the primary button (optional).

## 8. Guardrails
- No forecast or portfolio number appears on this screen, so no `.gr` line is needed in the main area. The shell footer carries the full disclosure.
- Fake headlines are shown inside quotation marks, next to a badge that says "Fake or hype", so a photo of the screen cannot be mistaken for us reporting the claim.
- Never repeat a hype claim as our own words. Never say a stock "will" do anything.
- Do not show the hidden instruction text here. Say only that hidden text tried to give the AI orders.
- Banned words list applies (see `logic/guardrails.md`).

## 9. Accessibility and projector
- Status is never colour alone: each badge has an icon and words, each check line has a tick, cross, warning mark or empty ring.
- Sizes: title 26px, row titles 15px, reasons 13.5px, checks 13px, nothing below 12.5px.
- Filters are real `button` elements with `aria-pressed`. The list is a `ul` of `article` rows, each with `aria-label` "{trust label}: {title}".
- Contrast: all badge text uses the `-deep` token on the `-soft` fill (above 4.5:1).
- Focus ring from `:focus-visible` (2px `dost`). No animation on this screen apart from skeleton shimmer, which stops under `prefers-reduced-motion`.

## 10. Build notes
Web, create:
- `src/pages/NewsCheck.tsx`
- `src/components/news/{TrustFilter,FeedList,FeedRow,TrustLadder}.tsx`
- `src/components/ui/{TrustBadge,CheckLine}.tsx` (shared with 09 to 14)
- Strings in `src/i18n/{en,hi}.ts` under `news.*`
- Route `/news` in `src/main.tsx`. The modal from 09 mounts inside this page when `?add=1` is present.

API, create:
- `apps/api/routers/feed.py` with `GET /api/feed`
- `apps/api/guardrails/trust_ladder.py` and `guardrails/injection_scanner.py` produce `trust`, `trust_reason` and `reasons` at ingestion time. The route only reads the `feed` table.

Build order: types, `TrustBadge` and `CheckLine`, the route with seeded data, the page, then the filter.

Shortcuts allowed: seed the 6 canonical items from a JSON file at start-up (`apps/api/store/seed_feed.json`) so the screen is never empty at judging. Live RSS and exchange ingestion can add to it. Stub: per-row source links for items that have no stored source.

## 11. Done when
- [ ] `/news` shows 6 rows with the counts All 6, Checked & true 2, Not confirmed yet 1, Fake or hype 2, Trick 1.
- [ ] Clicking "Fake or hype" leaves 2 rows and the URL reads `/news?trust=rejected`. Reloading keeps the filter.
- [ ] Every row has a badge with icon and words, a source, one reason sentence, its check lines, ticker pills and a used or kept-out tag.
- [ ] The two fakes and the trick PDF say "Kept out of research". The dividend rumour says "Kept out, on hold".
- [ ] "Paste something to check" opens the modal and the URL becomes `/news?add=1`.
- [ ] After running the fake fraud scenario on `/shock`, a new row appears here without a manual reload.
- [ ] Stopping the API and reloading shows the error card, not a blank page.
- [ ] At 1440×900 nothing scrolls except the list box when there are more than 6 items.
- [ ] Switching to हिं changes the title, button, filters and ladder.

## 12. Demo line
"Before our agents read anything, it lands here. Two items were confirmed at the source, one is on hold, and two fakes plus one booby-trapped PDF were kept out. Each one shows the exact checks it passed or failed."
