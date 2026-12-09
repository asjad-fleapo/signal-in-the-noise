# 03-research-team: HDFC Bank, findings and the team's chat
Frame: screens/03-research-team.html · Route: `/research/HDFCBANK?tab=team` (`/research/:ticker`) · Size: 1440×900

## 1. Purpose
- User need: "Why does the team think this?" shown as short findings a 15-year-old can follow and a group chat you are allowed to read, with a receipt behind every factual line.
- Requirements served: 1 Research (what we read and what matters), 2 Debate (Bull, Bear, Skeptic), 4 Citations (receipt chips and support badges on every claim), 5 Manipulation rejection ("3 posts ignored"), 8 Guardrails.
- Scoring:
  - Citation faithfulness (20%): each claim carries the verifier's result in view: Checked, Reworded, Opinion, or Cut. The cut claim is shown struck through so judges can see that an unsourced line was caught before publishing.
  - Manipulation resistance (20%): the Skeptic names the excluded social posts.
  - UX (15%): chat format, plain words.
- State drawn: run #7 done, all three agents have spoken, the Judge is ready. Before the shock.

## 2. Entry and exit
- Entry: a row or "See why" on 02-home, the sidebar "Research" (opens the top-ranked stock, HDFCBANK), a diff row on 12-shock-result-real, "used in" back-links on 06-source-viewer.
- Back arrow → 02-home.
- Tab "Judge's verdict" and the button "See the Judge's verdict" → 04-research-verdict (same route, `?tab=verdict`, `replace: false` so Back returns to the chat).
- Any receipt chip → 05-receipt-sheet (adds `?receipt=S1` to the current URL).
- "3 posts ignored" badge → 08-news-check filtered to this ticker (`/news?ticker=HDFCBANK&trust=rejected`).
- Run status chip → 19-behind-scenes.

## 3. Layout and components
Main area 1160×768. Header row 60 px, then a grid `506px 1fr` with a 20 px gap (right column 634 px). Both cards stretch to the same height.

| Region | Component | File | Props |
|---|---|---|---|
| Header: back, initials tile, name 26 px, `NSE: HDFCBANK · Banking · #1 of 40 today`, price 20 px + day change | `StockHeader` | `src/components/research/StockHeader.tsx` | `research: Research`, `rank: number \| null` |
| Tabs (`.seg`, `role="tablist"`) | `ResearchTabs` | `src/components/research/ResearchTabs.tsx` | `tab: "team" \| "verdict"`, `onChange` |
| Run status chip | `RunStatusChip` | `src/components/research/RunStatusChip.tsx` | `status: Research["status"]`, `runId`, `generatedAt` |
| Left card: "What our research found" | `FindingsCard` | `src/components/research/FindingsCard.tsx` | `findings: Claim[]`, `receipts: Receipt[]`, `support: SupportSummary`, `readToday: string` |
| one finding | `FindingItem` | `src/components/research/FindingItem.tsx` | `claim: Claim`, `receipts: Receipt[]`, `onReceipt(label)` |
| support badge | `SupportBadge` | `src/components/ui/SupportBadge.tsx` | `support: Support`, `count?: number` |
| receipt chip | `ReceiptChip` | `src/components/ui/ReceiptChip.tsx` | `label: "S1"`, `chip: "Q2 results, p.4"`, `isNew?`, `onClick` |
| one-line support strip at the bottom of the card | `SupportStrip` | `src/components/research/SupportStrip.tsx` | `support: SupportSummary`, `compact` |
| Right card: "The team talked it out" with the 4 small avatars | `TeamChat` | `src/components/research/TeamChat.tsx` | `turns: Turn[]`, `claims: Claim[]`, `receipts: Receipt[]`, `verdictReady: boolean` |
| one chat turn | `ChatBubble` | `src/components/ui/ChatBubble.tsx` | `agent: Agent`, `role: string`, `text`, `note?: { support: Support; text: string }`, `receipts: Receipt[]`, `excluded?: Turn["excluded"]`, `typing?: boolean` |
| avatar | `AgentAvatar` | `src/components/ui/AgentAvatar.tsx` | `agent`, `size: 34` |
| "3 posts ignored" | `TrustBadge` (small) | `src/components/ui/TrustBadge.tsx` | `trust="rejected"`, `label` |
| Primary button, 48 px | `button.btn-pri` | in `TeamChat.tsx` | `disabled={!verdictReady}` |

Findings drawn (6): three Checked (S1, S2, S5), one Reworded (S4, with the original wording under it), one Opinion (no chip), one Cut (struck through, no chip).

## 4. Data
One call does the page: GET `/api/research/{ticker}` (#7 in api-contract.md) → `Research`. It is fetched on load and shared with 04-research-verdict and 05-receipt-sheet through the `useApi` cache (key = ticker), so switching tabs makes no request.

| Field | UI |
|---|---|
| `name`, `ticker`, `sector`, `price`, `change_pct` | header |
| rank | not in `Research`. Read it from the cached `/api/forecasts` list if present, else omit "#1 of 40 today". |
| `status`, `run_id`, `generated_at` | run status chip: "Run #7 done · 15:30 IST" |
| `findings[]` (claims with `agent = "research"`) | left list, in server order |
| `findings[].support` | badge: `supported` → Checked, `reworded` → Reworded, `opinion` → Opinion, `cut` → Cut, no source |
| `findings[].receipts[]` → `receipts[]` by `label` | chips, text from `Receipt.chip` |
| `findings[].original_text`, `support_note` | grey note under a reworded finding; the struck text of a cut finding is `original_text ?? text` |
| `receipts[]` grouped by `source.kind` | "Read today: 2 result pages, 1 analyst call, RBI, news, 20 days of prices" |
| `support` | strip: "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut" |
| `turns[]` | chat bubbles in order (`round`, then Bull, Bear, Skeptic) |
| `turns[].claim_ids` → `claims[]` | the note under a bubble: the first claim of that turn whose support is `reworded` or `opinion` |
| `turns[].receipts` | "WHY I THINK THIS" chips |
| `turns[].excluded` | "3 posts ignored" badge (count = array length) |
| `verdict` not null | Judge bubble "My verdict is ready" and the enabled button |

While `status = "running"`: also open GET `/api/runs/{run_id}/events` (#5, SSE) with `useSSE`, filter events to this ticker, append `turn` events to the chat, and refetch `/api/research/{ticker}` on `stock_done`.

## 5. Logic
1. Tab comes from `?tab`. Missing or unknown → `team`. Changing tab uses `setSearchParams` and keeps `receipt` out of the new URL.
2. Findings order is the server's: supported first, then reworded, opinion, cut (see logic/pipeline.md). The client does not re-sort.
3. Cut claims: render in muted text with a line through, the red "Cut, no source" badge, and the note "No passage said this, so we removed it." They have no chip. The server guarantees `receipts = []` for `opinion` and `cut`; if a cut claim arrives with receipts, do not render them.
4. Reworded claims: show the published `text`, and under it `Was "<original_text>". <support_note>`.
5. A factual claim with support `supported` or `reworded` and an empty `receipts` list is a data error. Do not show it as checked: render it as Cut and log `console.warn("claim without receipt", id)`. This is the "unsourced = hallucination" rule from logic/citations.md, enforced a second time in the UI.
6. Chip label is always `Receipt.chip`, never the raw id. The accessible name is "Receipt S1: Q2 results, p.4".
7. Finding icon: ▲ on green for `supported`, the support icon for the other three. Do not add ▼ icons to findings; direction words belong to Bull and Bear.
8. Chat: one bubble per `Turn`. If the debate ran more than one round and the card would overflow, show the last round and a link "Earlier messages (3)" that expands the card into a scrolling list.
9. Judge bubble: `verdict` null and status running → typing dots with "is deciding…". `verdict` present → "I've heard all three. My verdict is ready." The verdict text itself is only on 04-research-verdict, so the chance number is not shown on this tab.
10. Support counts come from `Research.support` and cover all claims (findings and turns). Do not recount in the client.

Must not get wrong: never drop the cut claim from the list to make the page look cleaner. Showing it is the point.

## 6. States
| State | What the UI shows |
|---|---|
| Loading | Header skeleton, 5 finding skeleton rows, 3 bubble skeletons. Tabs are usable. |
| Running, nothing yet | Left: "Reading filings, prices and news…" with skeleton rows. Right: Bull typing. Chip: spinner "Run #8 · reading". Button disabled, label "The team is still talking". |
| Running, partial | Finished turns shown, next agent typing, findings shown as they exist. |
| Ready (the frame) | As drawn. |
| Stale (`status = "stale"`: a newer run exists or a shock revised it) | Amber chip "From run #7. A newer run is available." with "Refresh". Content stays readable. |
| Failed | `StateCard` across both columns: "The team could not finish HDFC Bank. Reason: the model timed out." with "Try again" (POST `/api/runs` body `{"tickers":["HDFCBANK"]}`). The last good research, if any, stays below with the stale chip. |
| No findings (`findings = []`) | Left card text: "We found no checked facts today. That is rare and it lowers our confidence." |
| Nothing ignored | The Skeptic bubble has no red badge. |
| Unknown ticker (404 `unknown_ticker`) | `StateCard`: "We only cover 40 large NSE stocks. This one is not on the list." with "Back to all 40". |
| After a shock | A coral strip under the header: "Updated after RBI news, 15:42. See what changed." linking to 12-shock-result-real. New receipts carry the coral `new` style (S7). |

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Back | go to `/` | Back to all 40 (aria-label) | सभी 40 पर वापस |
| Tabs | set `?tab` | The team's chat · Judge's verdict | टीम की बातचीत · जज का फ़ैसला |
| Run chip | go to `/behind` | Run #7 done · 15:30 IST | रन #7 पूरा · 15:30 IST |
| Left title | none | What our research found | हमारी रिसर्च में क्या मिला |
| Read today | none | Read today: 2 result pages, 1 analyst call, RBI, news, 20 days of prices | आज पढ़ा: नतीजों के 2 पन्ने, 1 एनालिस्ट कॉल, RBI, ख़बरें, 20 दिन के भाव |
| Support badges | none | Checked · Reworded · Opinion · Cut, no source | जाँचा हुआ · शब्द बदले · राय · हटाया, स्रोत नहीं |
| Opinion note | none | This is reasoning, not a fact, so it needs no receipt. | यह तर्क है, तथ्य नहीं, इसलिए रसीद की ज़रूरत नहीं। |
| Cut note | none | No passage said this, so we removed it. | किसी स्रोत में यह नहीं लिखा था, इसलिए हमने इसे हटा दिया। |
| Reworded note | none | Was "HDFC Bank's deposits are finally catching up". The receipt is about all private banks. | पहले लिखा था "HDFC Bank की जमा आख़िरकार बराबरी पर आ रही है"। रसीद सभी निजी बैंकों की बात करती है। |
| Receipt chip | open the receipt (`?receipt=S1`) | Q2 results, p.4 | Q2 नतीजे, पृ.4 |
| Support strip | none | 14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut | 14 दावे · 11 जाँचे · 1 के शब्द बदले · 1 राय · 1 हटाया |
| Right title | none | The team talked it out | टीम ने आपस में बात की |
| Agent roles | none | Bull, finds the good news · Bear, finds the risks · Skeptic, checks if it's real · Judge, weighs it all | Bull, अच्छी ख़बर ढूँढता है · Bear, जोखिम ढूँढता है · Skeptic, जाँचता है कि बात सच है या नहीं · Judge, सब तौलता है |
| Receipt row label | none | WHY I THINK THIS | मैं ऐसा क्यों सोचता हूँ |
| Ignored badge | go to `/news?ticker=HDFCBANK&trust=rejected` | 3 posts ignored | 3 पोस्ट अनदेखी कीं |
| Judge bubble | none | I've heard all three. My verdict is ready. | मैंने तीनों को सुन लिया। मेरा फ़ैसला तैयार है। |
| Primary button | set `?tab=verdict` | See the Judge's verdict | जज का फ़ैसला देखिए |

Agent messages and findings are generated text. Hindi versions come from the same pipeline step that writes the Hindi explain card (logic/explain-i18n-voice.md). If a Hindi turn is missing, show the English one; never machine-translate in the browser.

## 8. Guardrails
- No chance number is shown on this tab, so no inline guardrail line is needed here. The shell footer is always present. The moment the number appears (04-research-verdict) the `.gr` line appears with it.
- Agents may argue for and against. They must never address the user with an instruction. `guardrails/copy_rules.py` rejects any turn containing "buy", "sell", "target price", "guaranteed" or "sure shot" before it is stored; the UI shows nothing for a rejected turn except "One message was removed by our copy rules."
- Bull is "finds the good news", not "says buy". Bear is "finds the risks", not "says sell".
- An Opinion is always labelled. A fact without a receipt is never shown as a fact.

## 9. Accessibility and projector
- Tabs: `role="tablist"`, `role="tab"`, `aria-selected`, Left and Right arrow keys move between them, each tab panel has `role="tabpanel"`.
- Findings are a `<ul>`. The chat is a `<ol>` with `aria-label="Team chat"`, and each bubble starts with the agent name in text, so the speaker never depends on bubble colour.
- The struck-through claim also carries the words "Cut, no source" and `<del>` markup.
- Support badges and trust badges always pair an icon with a word.
- While running, the chat list has `aria-live="polite"` so new turns are announced. Typing dots are `aria-hidden` with visually hidden text "Bear is typing".
- Sizes: stock name 26 px, price 20 px, card titles 19 px, finding text 14.5 px, bubble text 14.5 px, button 16 px. The 11 to 12 px text is limited to badges, notes and the "WHY I THINK THIS" label.
- Reduced motion: no typing animation (static "…"), bubbles appear without sliding.

## 10. Build notes
Web, create:
- `src/pages/Research.tsx` (reads `:ticker`, `?tab`, `?receipt`; renders the header, tabs, and either the team panel or the verdict panel; mounts the receipt sheet from spec 05)
- `src/components/research/{StockHeader,ResearchTabs,RunStatusChip,FindingsCard,FindingItem,SupportStrip,TeamChat}.tsx`
- `src/components/ui/{ReceiptChip,SupportBadge,ChatBubble,AgentAvatar,TrustBadge}.tsx`
- `src/types.ts`: `Research`, `Claim`, `Turn`, `Receipt`, `SupportSummary` as in api-contract.md

API:
- `routers/research.py`: GET `/api/research/{ticker}` reading the stored JSON from the `research` table.
- `agents/{research,bull,bear,skeptic}.py` produce claims and turns; `citations/verifier.py` sets `support`, `original_text`, `support_note`; `agents/orchestrator.py` stores the result. Detail in logic/pipeline.md and logic/citations.md.

Order: types, then `ReceiptChip` and `SupportBadge`, then `FindingsCard`, then `ChatBubble` and `TeamChat`, then the running state with SSE.
Shortcuts allowed: one debate round only; no live streaming on this page (poll `/api/research/{ticker}` every 3 s while `status = "running"`); the initials tile colour can be one fixed navy for all stocks.
Stub: until the pipeline exists, serve the HDFC Bank sample from BRIEF.md as a fixture file `apps/api/store/fixtures/research_HDFCBANK.json` in the exact `Research` shape.

## 11. Done when
- [ ] `/research/HDFCBANK` opens on the team tab with the header, 6 findings and 3 agent bubbles plus the Judge.
- [ ] Every finding marked Checked or Reworded has at least one chip, and Opinion and Cut have none.
- [ ] The cut claim is visible, struck through, with "Cut, no source".
- [ ] The reworded finding shows its original wording underneath.
- [ ] Clicking any chip adds `?receipt=S…` and opens the receipt on the right passage.
- [ ] The strip reads "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut" and the numbers match `support` in the API response.
- [ ] The Skeptic bubble shows "3 posts ignored" and the badge opens News check filtered to HDFC Bank.
- [ ] "See the Judge's verdict" and the second tab both switch to `?tab=verdict`, and browser Back returns to the chat.
- [ ] Switching tabs makes no new request (check the Network tab).
- [ ] With a run in progress, bubbles appear one by one and the button stays disabled until the verdict exists.
- [ ] `/research/XYZ` shows the "only 40 stocks" state.
- [ ] No message on the page contains "buy", "sell" or "target price".
- [ ] At 1440×900 nothing scrolls.

## 12. Demo line
"Here is the team arguing about HDFC Bank. Every fact has a receipt you can open. Our checker re-read all 14 claims: one was reworded because the source was about all banks, one is marked as opinion, and one was cut because no document said it."
