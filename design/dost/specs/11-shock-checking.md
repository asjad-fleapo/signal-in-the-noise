# 11-shock-checking: Market Shock, checking
Frame: screens/11-shock-checking.html · Route: `/shock/shk_0003` (`/shock/:shockId`, status running) · Size: 1440×900

## 1. Purpose
- User need: while the system checks an item, the room must be able to follow what is happening and see that nothing has been changed yet.
- The frame shows the rate hike 21 seconds in: steps 1 to 4 done, step 5 "Team re-thinks" running, steps 6 and 7 waiting.
- Requirements served: 5 (the checks tick one by one, with the evidence), 2 (the debate streams live), 4 (the new receipt S7 appears the moment it is added), 8 (old chances are greyed and labelled, nothing is promised).
- Scoring it moves: manipulation resistance (20%) because the scan and "Is it real?" visibly finish before any agent speaks. Citation faithfulness (20%) because agents cite S7 in their first lines. Engineering (10%) because time and cost count up live. Explainability and UX (15%).

## 2. Entry and exit
Arrive from:
- 10-shock-idle or 09-add-item after `POST /api/shock` returns `202`.
- A direct link or a reload of `/shock/:shockId` while it runs (the stream replays).
- 08-news-check, a row marked "Checking now…".

Leave to (automatic, on the `done` event, same route):
- `outcome: "changed"`: 12-shock-result-real.
- `outcome: "rejected"`: 13-shock-result-fake.
- `outcome: "quarantined"`: 14-shock-result-injection.
- `outcome: "held"`: the layout of 13 with the "Not confirmed yet" badge and wording (see spec 13).

Manual: a receipt chip opens the receipt drawer (`?receipt=S7`, same as 05-receipt-sheet). Sidebar navigation is allowed, the run continues on the server and can be re-opened.

## 3. Layout and components
Same page and grid as 10-shock-idle (`pages/Shock.tsx`, header 56, gap 16, columns 696, grid `360px 380px 1fr`). See spec 10 for the shared parts. What differs:

Header: eyebrow "Market Shock · check shk_0003", `h1` "Checking it now. Nothing changes until it's confirmed.", status pill "Running · step 5 of 7" with a pulsing dot (`role="status"`).

Column 1, "1 · You sent this":
- `SubmittedItem` (`src/components/shock/SubmittedItem.tsx`). Props: `item: FeedItem`, `locked: boolean`. Grey read-only card: lock icon and "Locked while we check", the text at 20px, the `LinkPreview` row, "Pasted text + link · sample 'Rate hike'".
- `RunMeter` (`src/components/shock/RunMeter.tsx`). Props: `seconds: number`, `cost: Cost | null`, `running: boolean`. Two tiles: "Time so far 0:21" and "Cost so far ₹5.80, 14 calls so far". Numbers at 40px.
- `StepProgress` (`src/components/shock/StepProgress.tsx`). Props: `steps: StepView[]`. "Step 5 of 7 · 4 done · 1 running · 2 to go" over 7 segments.
- The primary button, disabled, with a spinner: "Checking…".
- Line: "One check at a time. You can send the next one when this ends."

Column 2, "2 · We check, step by step": `StepList` (props in spec 10) with live data.
- Done steps: green tick, the title, the time taken on the right, then `detail` or the sub-checks (`CheckLine`).
  - 1 Got it: "RBI repo rate +25 bps → 5.75%" · 0.1 s
  - 2 Scanning for tricks: ✓ No hidden text, ✓ No instructions · 0.1 s
  - 3 Is it real?: ✓ RBI website · press release found, ✓ 3 news outlets · all agree, ✓ Exchange notice · on NSE · 6 s
  - 4 Reading fresh sources: "Added 1 new receipt", `ReceiptChip` S7 "RBI press release" with `isNew` (class `rc new`) and a "NEW" tag · 5 s
- Active step: `.step.active` (soft fill, ring spinner on the number): 5 Team re-thinks, "Bear and Skeptic done. Bull is typing.", "10 s…".
- Pending steps: 6 Judge updates, 7 Risk check, numbered, grey.

Column 3, "3 · The team is re-thinking":
- Sub-line: "HDFC Bank · stock 1 of 4" and the three agent avatars.
- `LiveDebate` (`src/components/shock/LiveDebate.tsx`). Props: `ticker: string`, `turns: LiveTurn[]`, `receipts: Receipt[]`. Uses `ChatBubble` and `AgentAvatar` from `src/components/ui/`.
  - Bear, done: "This is what I was worried about: deposit costs go up first." with chip S7.
  - Skeptic, done: "It is real, RBI's own release says 5.75%. But 25 bps is a small step. Don't over-react." with chip S7.
  - Bull, typing: three blinking dots (`.typing`).
- `WatchGrid` with `mode="updating"`: header "Chances before this news" and a pill "updating…" with a small spinner. Four grey tiles: HDFCBANK 62, ICICIBANK 59, RELIANCE 58, TCS 47, each labelled "was".
- `GuardrailLine`: "These are the old chances, out of 100. New ones show only after the Judge and the risk check finish. Education, not investment advice. Practice money only."

## 4. Data
| When | Call | Use |
|---|---|---|
| On mount | `GET /api/shock/{shock_id}` (§15) | `item` for column 1, `status` to pick the state. If `status === "done"`, skip the stream and render the result. If `404`, show "not found" |
| On mount, if status is running | `GET /api/shock/{shock_id}/events` (§14), SSE | Everything live on this frame |
| From cache | `GET /api/forecasts` (§6) | The "before" numbers in column 3 |

Hook: `useShockStream(shockId)` in `src/hooks/useShockStream.ts`, built on `useSSE`. It owns one `EventSource` and a reducer (`src/components/shock/shockReducer.ts`) and returns:

```ts
interface ShockLive {
  conn: "connecting" | "open" | "retrying" | "polling" | "closed";
  steps: Record<ShockStep, { state: "pending" | "active" | "done" | "fail" | "warn" | "skip"; title: string; detail: string | null; ms: number | null; checks: { key: string; state: "ok" | "fail" | "warn" | "pending"; text: string; note: string | null }[] }>;
  receipts: Receipt[];                                   // new ones only, in arrival order
  tickers: string[];                                     // stocks being re-thought, in first-seen order
  turns: Record<string, (Turn & { typing: boolean })[]>; // by ticker
  diffs: ShockDiff[];
  portfolio: ShockResult["portfolio"];
  cost: Cost | null;
  result: ShockResult | null;
  error: { code: string; detail: string } | null;
}
```

### SSE event → UI mapping
All events are named, so each needs `es.addEventListener(name, handler)`. `es.onmessage` never fires for them.

| Event | Payload | Reducer | UI effect |
|---|---|---|---|
| `step` with `state: "active"` | `{step, state, title, detail, ms}` | set `steps[step].state = "active"`, store `title`, `detail` | The row gets `.step.active`: soft fill, spinning ring, number kept. Header pill becomes "Running · step N of 7". `StepProgress` segment N pulses. A local counter starts for the "10 s…" label |
| `step` with `state: "done"` | same, `ms` filled | state `done`, store `detail`, `ms` | Green tick replaces the number. `detail` shows under the title unless the step has checks. Time on the right: under 1 s as "0.1 s", otherwise whole seconds |
| `step` with `state: "fail"` | same | state `fail` | `.step.fail`: red fill, cross icon, `detail` in bold. Timer keeps running until `done` arrives. Column 2 sub-line becomes "Stopped at step N." See section 6 |
| `step` with `state: "warn"` | same | state `warn` | `.step.warn`: amber fill, warning icon, `detail` shown. The run may continue or stop, depending on what follows |
| `step` with `state: "skip"` | same | state `skip` | `.step.skip`: 45% opacity, title struck through, and the words "Not needed" as the detail (never opacity alone) |
| `check` | `{step, key, state, text, note}` | upsert into `steps[step].checks` by `key` | A `CheckLine` under that step: `ok` green tick, `fail` red cross, `warn` amber mark, `pending` empty ring. `text` in bold, then "· note" in grey. A `pending` check later replaced by `ok` or `fail` keeps its position |
| `receipt` | `Receipt` | append to `receipts` if `label` is new | A `ReceiptChip` with `isNew` under step 4 ("Added N new receipt(s)") and available to chat bubbles that cite it |
| `turn`, typing | `{ticker, state: "typing", turn: {id, agent, round}}` | add `ticker` to `tickers` if new, upsert turn by `turn.id` with `typing: true` | A bubble for that agent with three dots. Sub-line shows the stock name and "stock i of n". Step 5 detail becomes "{Agent} is typing." |
| `turn`, full | `{ticker, turn: Turn}` | upsert by `turn.id` with `typing: false` | The dots are replaced by `turn.text`. `turn.receipts` render as chips under the bubble. `turn.excluded` renders as "3 posts ignored" |
| `diff` | `ShockDiff` | upsert into `diffs` by `ticker` | That stock's grey tile stops saying "was": it shows `before` struck through and `after` in full colour with ▼ or ▲ and the point change. The other tiles stay grey |
| `portfolio` | `ShockResult["portfolio"]` | store | Under step 7: "Bank share 27% → 21% (limit 30%)" as its detail. Full view is on frame 12 |
| `cost` | `Cost` | store, and re-base the timer: `startedAt = Date.now() - cost.seconds * 1000` | `RunMeter`: "₹5.80" from `inr` (2 decimals under ₹100), "14 calls" from `llm_calls`. The timer ticks locally every 250 ms between cost events |
| `done` | `ShockResult` | store `result`, set `conn = "closed"` | Call `es.close()` (otherwise the browser reconnects and replays forever). Freeze the timer at `result.cost.seconds`. Hold 800 ms so the last tick is seen, then render the result state for `result.outcome` (section 2). Invalidate the cache keys for forecasts, feed, portfolio, ledger and runs |
| `error` (server event) | `{code, detail}` | store `error`, set `conn = "closed"` | Call `es.close()`. See "On error" in section 6 |

Which stock the chat shows: the ticker of the most recent `turn` event. Earlier stocks collapse to one line each above the card ("HDFC Bank: 3 messages").

The "before" tiles use `tickers` once the first `turn` arrives. Until then they use `item.tickers` from the GET, and if that is empty, `SHOCK_WATCH` from spec 10.

Contract notes and additions (also listed in the report):
- `turn` typing shape. The contract says "state: typing first, then the full turn". This spec assumes the typing event is `{ticker, state: "typing", turn: {id, agent, round}}` and the full one carries the same `turn.id`.
- `GET /api/shock/{id}` must answer `200` with `status: "running"` and `item` filled while the run is in progress.
- Optional: `tickers: string[]` on the `step` event for `research`, so the "before" tiles can switch to the affected stocks before the first turn.

## 5. Logic
1. Mount: read `location.state.startedAt` if present (fresh submit) so the timer starts at once. Then GET the shock, then open the stream.
2. Step states only move forward. Rank: pending 0, active 1, then done, fail, warn, skip all 2. The reducer ignores an event that would lower a step's rank. This makes replays safe.
3. All upserts are keyed (step key, check `key`, receipt `label`, turn `id`, diff `ticker`), so applying the same event twice changes nothing.
4. Pacing for the room: the pipeline can finish steps 1 and 2 in 0.2 s. Queue incoming `step` and `check` events and apply them at least 600 ms apart for steps and 250 ms apart for checks. `turn`, `cost`, `receipt` apply at once. The queue is flushed without delay when it holds events from a replay (see reconnect) or when `done` has arrived and the queue would add more than 2 s.
5. Timer: `m:ss` from `Date.now() - startedAt`, re-based on every `cost` event. It never runs backwards: if a re-base would lower the shown value, keep the shown value until real time catches up.
6. The submitted item is read-only for the whole run. The primary button stays disabled until `done` or `error`.
7. Derived sub-line in column 2: before `verify` is done "Checking…", after `verify` done "It is real. Now the team re-thinks.", after a fail "Stopped at step N. Nothing changes."
8. Must not get wrong: column 3 never shows a new chance before its `diff` event, and never as final until `done`. The grey "was" numbers are the committed version 1 values.
9. Must not get wrong: text from `turn.text`, `check.text` and `item` is rendered as plain text (React default). Never use `dangerouslySetInnerHTML` on this page. A hostile item must not be able to inject markup.
10. Must not get wrong: the `error` listener receives two different things. A server `error` event is a `MessageEvent` with `data`. A connection failure is a plain `Event` with no `data`. Check `"data" in e && e.data` before parsing.

Server side (`apps/api/routers/shock.py`): `StreamingResponse` with `text/event-stream`, headers `Cache-Control: no-cache` and `X-Accel-Buffering: no`, a comment line `: ping` every 10 s so the proxy on Render keeps the stream open, the stream ends after `done` or `error`. Events are appended to an in-memory list per shock id and to `shocks.events_json`. A new connection first gets every stored event in order, then live ones. Flow and timings: `logic/market-shock.md`. Expected timings for the rate hike: received 0.1 s, scan 0.1 s, verify 6 s, research 5 s, debate 17 s, judge 6 s, risk 4 s, total 38 s.

## 6. States
- Connecting (before the first event): column 1 from the GET, column 2 with step 1 active, column 3 with grey tiles and "The team has not started yet."
- Before step 5: column 3 has no chat. It shows the placeholder "The team speaks only after the item passes step 3."
- The frame: as described in section 3.

On reconnect:
- Connection drops (`error` with no data, `readyState` is CONNECTING): set `conn = "retrying"`. Keep everything on screen. The header pill reads "Reconnecting…" with a warning icon. The timer keeps ticking.
- `EventSource` retries by itself. When it re-opens, the server replays every event from the start. Do not clear the state. The reducer rules 2 and 3 make the replay a no-op for what is already shown, and anything missed is filled in. Replayed events skip the pacing queue: treat every event that arrives within 500 ms of `open` as replay.
- After 3 failed attempts in a row, or 15 s without `open`: close the stream, set `conn = "polling"`, and call `GET /api/shock/{id}` every 2 s. Column 2 keeps the last known steps under the note "Live updates paused. We are still checking." When the GET returns `status: "done"`, render the result. When it returns `status: "failed"`, go to "On error".
- Reload or a second viewer: same as a re-open, the whole run replays and the timer re-bases from the first `cost` event.

On error:
- Server `error` event, or `status: "failed"` from the GET: stop the timer, mark the active step with `.step.warn` and the detail "This step broke on our side." Later steps stay pending (not struck through).
- Column 3 shows a `StateCard`. Call `GET /api/shock/{id}` once to read `ledger_rows_written`. If 0: "Something broke on our side. Nothing was changed." If above 0: "It broke part-way. N stocks were updated before that. See the report card." Buttons: "Try again" (back to `/shock` with the composer refilled from `item`) and "See report card".
- `404` on mount: `StateCard` "We can't find that check." with a link to `/shock`.

On a step with state fail:
- The step turns red with a cross and its failing checks listed. The server then sends each later step once with `skip`, then `done`.
- Skipped steps are struck through with "Not needed". The chat never starts. The grey tiles lose the "updating…" pill and read "unchanged".
- `done` arrives with `outcome: "rejected"` (fail at `verify`) or `"quarantined"` (fail at `scan`), and the page renders 13 or 14 after the 800 ms hold. Cost shows "3 calls · ₹0.60" or "0 calls · ₹0".

On a step with state warn:
- Amber row with a warning icon and the detail. If the later steps arrive as `skip` (for example `verify` could not confirm, `outcome: "held"`), treat it like fail but with the wording "Not confirmed yet. Nothing changes for now."
- If later steps go on as normal, the warn row simply stays amber in the list.

On a step with state skip and no earlier fail (for example `risk` when no holding is touched): struck through, "Not needed this time", and the run goes on to `done`.

Other:
- Run longer than 90 s: the time tile adds "Taking longer than usual. Still checking."
- Tab hidden: keep the stream open. On return, flush the pacing queue at once.
- Reduced motion: no spinner, pulse or typing animation. The active step shows the word "now" next to its title and the typing bubble shows "typing…" as text.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Title | none | Checking it now. Nothing changes until it's confirmed. | अभी जाँच रहे हैं। पुष्टि होने तक कुछ नहीं बदलता। |
| Status pill | none | Running · step 5 of 7 | चल रहा है · क़दम 5 / 7 |
| Status pill, retry | none | Reconnecting… | दोबारा जुड़ रहे हैं… |
| Column 1 label | none | You sent this | आपने यह भेजा |
| Lock line | none | Locked while we check | जाँच के दौरान बंद |
| Timer | none | Time so far | अब तक का समय |
| Cost | none | Cost so far · 14 calls so far | अब तक की लागत · अब तक 14 कॉल |
| Disabled button | none | Checking… | जाँच रहे हैं… |
| Step 4 detail | none | Added 1 new receipt | 1 नई रसीद जोड़ी |
| Receipt chip S7 | open drawer `?receipt=S7` | RBI press release · NEW | RBI प्रेस विज्ञप्ति · नई |
| Step 5 detail | none | Bear and Skeptic done. Bull is typing. | Bear और Skeptic बोल चुके। Bull लिख रहा है। |
| Skipped step | none | Not needed | ज़रूरत नहीं पड़ी |
| Column 3 label | none | The team is re-thinking | टीम दोबारा सोच रही है |
| Tiles header | none | Chances before this news · updating… | इस ख़बर से पहले की संभावना · बदल रही है… |
| Tile caption | none | was | पहले |
| Paused note | none | Live updates paused. We are still checking. | लाइव अपडेट रुके हैं। जाँच जारी है। |
| Error card | back to `/shock` | Something broke on our side. Nothing was changed. Try again | हमारी तरफ़ कुछ गड़बड़ हुई। कुछ नहीं बदला। फिर कोशिश करें |

There is no cancel control: the contract has no cancel endpoint and a run is under a minute.

## 8. Guardrails
- The old chances are grey, labelled "was" and "updating…", and sit above a `.gr` line that says new ones show only after the Judge and the risk check finish.
- Agent lines are opinions inside chat bubbles with the agent's name. They are never restated by the page as a conclusion.
- Bear's line talks about costs, not about what to do with the stock. Any agent text that contains a banned phrase is replaced server side before it is streamed (`guardrails/copy_rules.py`, `logic/guardrails.md`).
- The header repeats "Nothing changes until it's confirmed." for the whole run.
- No direction arrow or new number appears before its `diff` event.

## 9. Accessibility and projector
- Largest-type screen in the set with frame 10: title 28px, timer and cost 40px, old chances 30px, step titles 18px, chat text 15.5px, checks 13.5px. Nothing under 12.5px.
- Every state has an icon and a word: tick for done, spinner ring plus the number and a seconds counter for active, cross for fail, warning mark for warn, strike-through plus "Not needed" for skip.
- The step list and the chat are `aria-live="polite"`. The timer has `role="timer"` and is not announced every second. The status pill is `role="status"`.
- The active step has `aria-current="step"`.
- Animations: ring spinner, pulse dot, typing dots, all removed under `prefers-reduced-motion` with the text fallbacks in section 6.
- Chat bubbles keep the agent colour as a soft fill only. The agent is always named in text next to an avatar.

## 10. Build notes
Web, create:
- `src/hooks/useSSE.ts` (generic: url, named-event map, returns `conn`), `src/hooks/useShockStream.ts`
- `src/components/shock/{shockReducer.ts,SubmittedItem,RunMeter,StepProgress,LiveDebate}.tsx`, extend `StepList` and `WatchGrid` from spec 10
- `src/pages/Shock.tsx`: choose idle, running or result from `shockId`, GET status and `live.result`
- Strings under `shock.live.*` in `src/i18n/{en,hi}.ts`

API, create:
- `apps/api/routers/shock.py`: `GET /api/shock/{id}/events` and `GET /api/shock/{id}`
- `apps/api/agents/orchestrator.py`: `run_shock(shock_id)` emitting events through one `emit(shock_id, event, data)` helper that appends to memory, writes `events_json` and wakes waiting streams
- `guardrails/injection_scanner.py` (step 2, no model call), `guardrails/trust_ladder.py` (step 3), then `agents/{research,bull,bear,skeptic,judge}.py` for the touched tickers only, `portfolio/{limits,stress}.py` for step 7

Build order: reducer with a recorded event list (a JSON file of the 38 s rate-hike run played back with timers), then the three columns against that playback, then the real stream, then reconnect and polling.

Shortcuts allowed: keep the recorded event files for the three scenarios in `apps/api/data/samples/` and let `preset` runs replay them with real timing if the live model call fails on stage (the README must say when a replay was used). Token-by-token text streaming is not needed: typing dots, then the whole turn. Stub: collapsing earlier stocks' chats, show only the latest stock.

## 11. Done when
- [ ] Submitting the rate hike from `/shock` shows step 1 ticking within half a second, with the item locked in column 1.
- [ ] Steps tick in order with at least a visible beat between them, and step 3 shows three check lines appearing one by one.
- [ ] Chip S7 with the "NEW" tag appears under step 4 and opens the receipt drawer.
- [ ] During step 5 the Bear and Skeptic bubbles appear with their S7 chips, and Bull shows typing dots before his text.
- [ ] The timer counts up every second and the cost tile changes at least three times during the run.
- [ ] The four old chances stay grey with "was" until their own change arrives.
- [ ] Reloading the page mid-run rebuilds the same screen within a second and the timer continues from the right value.
- [ ] Turning Wi-Fi off for 5 s and on again shows "Reconnecting…", then carries on with no duplicate bubbles or checks.
- [ ] Stopping the API mid-run leads to "Live updates paused", then the error card, never a frozen screen.
- [ ] The fake fraud scenario turns step 3 red, strikes through steps 4 to 7 with "Not needed", and lands on frame 13 with "3 calls · ₹0.60".
- [ ] The trick PDF scenario turns step 2 red, shows "0 calls · ₹0", and lands on frame 14.
- [ ] After the result shows, the browser network tab shows the event stream closed, not reconnecting.
- [ ] Nothing scrolls at 1440×900 during the whole run.

## 12. Demo line
"Watch the middle column. It scanned for tricks, confirmed the hike on RBI's own site, and added the press release as a new receipt. Only now is the team allowed to argue, and the old numbers stay grey until the Judge and the risk check are done."
