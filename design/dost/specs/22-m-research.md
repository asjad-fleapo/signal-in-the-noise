# 22-m-research: HDFC Bank verdict on a phone (later pass)

Frame: screens/22-m-research.html · Route: `/research/:ticker` at widths under 768px · Size: 390×844

## 1. Purpose
The phone version of the research screen. It puts the Judge's verdict first, then the team talk, then the support summary, in one scrolling column.

- Requirements shown: 2 debate, 3 forecast, 4 citations, 8 guardrails. Research findings (1) sit lower in the scroll.
- Scoring: explainability and UX (15%), and it keeps citation faithfulness (20%) visible: every bubble has its receipt chips and a support badge.
- Status: later pass. Desktop frames 03, 04 and 05 are the build target.

## 2. Entry and exit
- Arrive: a row on 21-m-home, or the Research tab (opens the last ticker, default HDFCBANK).
- Back arrow → 21-m-home.
- A receipt chip → bottom sheet with the passage (phone form of 05-receipt-sheet). "Open the full document" in the sheet → 06-source-viewer.
- "All 4 turns" → scrolls to the full team talk, lower on the same screen.
- "Listen" → reads the verdict aloud (same as 17-explain-en).
- Below the fold: "Add to practice portfolio (paper) · 6%" → paper trade, then a toast with a link to the Portfolio tab.

## 3. Layout and components
Logic owners: `specs/03-research-team.md` (findings, team talk), `specs/04-research-verdict.md` (verdict, range, backtest line, paper add), `specs/05-receipt-sheet.md` (receipts). This spec lists the phone changes only.

Desktop shows Team and Verdict as two tabs (`?tab=team|verdict`). On a phone there are no tabs: one column, verdict first.

| Region | Height | Component | Change from desktop |
|---|---|---|---|
| Status area | 52 | `MobileShell` header, `variant="detail"` | Back, name, price line, Listen. |
| Verdict card | 176 | `research/VerdictCard.tsx` with `compact` | `DotGrid` at 8px dots and 3px gaps (107px square) beside the number. For and against points move below the fold. |
| Range | in card | `ui/Meter` | "Likely range: 55 to 68" with a mark at 50 ("coin flip"). |
| Backtest line | 52 | `ui/BacktestTag` + text | Same sentence, two lines. |
| Team talk | 22 + 2 × 127 | `ui/ChatBubble`, `ui/AgentAvatar` | First 2 turns only (Bull, Bear), text clamped to 3 lines, 28px avatars. Skeptic and Judge follow on scroll. |
| Support summary | 51 | `research/SupportSummary.tsx` | One line of counts with icons. |
| Guardrail line | 32 | `ui/GuardrailLine` | Directly under the numbers. |
| Below the fold | scroll | `research/Findings.tsx`, remaining turns, `research/PaperAdd.tsx` | Same content as desktop, stacked. |
| Strip and tabs | 30 + 64 | `GuardrailFooter short`, `TabBar` | Research tab active. |

Receipt: `ui/Sheet.tsx` slides up to 70% height with the quote highlighted. On desktop this is a side drawer. The URL still carries `?receipt=S1`.

## 4. Data
One call, the same as desktop: GET `/api/research/{ticker}` (`api-contract.md` #7).
- `forecast.p_yes` → 62 and `DotGrid n`. `forecast.band` → "55 to 68". `forecast.question` → the line under the number.
- `calibration_note` → "When we said 60–65, it happened 58 times in 100 (n=212)".
- `turns[0..1]` → the two bubbles. `turns[i].receipts` → chips, labels from `receipts[].chip`.
- `claims[].support` for the turn's claims → the badge (the least trusted status in the turn wins: cut, then reworded, then opinion, then checked).
- `support` → "14 claims · 11 checked · 1 reworded · 1 opinion · 1 cut".
- `verdict.suggested_weight_pct` → 6% on the paper add button. POST `/api/portfolio/paper-trades` on tap.

## 5. Logic
No new logic. Rules for the chance, band, shrinkage and the backtest sentence are in `logic/forecast-and-calibration.md`. Support statuses are in `logic/citations.md`. Phone-only rules:
1. Show two turns in the first viewport, in `round` then agent order (Bull, Bear). Never drop the Bear in favour of two positive turns.
2. Clamp bubble text at 3 lines with "more". Never clamp a receipt chip row.
3. If a turn has more than 2 chips, show 2 and "+1".

## 6. States
As in `specs/20-states.md`, row "03/04 Research". Phone forms: loading shows the dot grid as 100 empty dots and "The Judge is deciding…". Error and offline use the full-width panel. A stale price is tagged "old prices" in the status area price line.

## 7. Interactions and copy
| Control | EN | HI |
|---|---|---|
| Number | "62 out of 100" | "100 में से 62" |
| Question line | "chance HDFC Bank beats NIFTY 50 by 6 Jan 2027" | "संभावना कि HDFC बैंक 6 जन 2027 तक NIFTY 50 से बेहतर करे" |
| Range | "Likely range: 55 to 68" · "50 = coin flip" | "संभावित दायरा: 55 से 68" · "50 = सिक्का उछालना" |
| Backtest | "When we said 60–65, it happened 58 times in 100 (n=212). Live results start 6 Jan 2027." | "जब हमने 60–65 कहा, 100 में 58 बार ऐसा हुआ (n=212)। असली नतीजे 6 जन 2027 से।" |
| Team title, link | "The team talked it out" · "All 4 turns" | "टीम ने आपस में बात की" · "सभी 4 बातें" |
| Support | "Our checker re-read all 14 claims" | "हमारे जाँचकर्ता ने सभी 14 दावे दोबारा पढ़े" |
| Paper add | "Add to practice portfolio (paper) · 6%" | "अभ्यास पोर्टफ़ोलियो में जोड़ें (काग़ज़ी) · 6%" |
| Listen | "Listen" | "सुनिए" |

## 8. Guardrails
- `GuardrailLine` under the support summary: "A chance, not a promise. Education, not investment advice. Not a SEBI-registered adviser."
- The BACKTEST tag is always on the calibration sentence. No live track record is shown.
- The paper add button always says "(paper)". No action verbs that suggest a real trade.
- Fixed strip above the tab bar as on every phone screen.

## 9. Accessibility and projector
- Not shown on the projector. The number is 44px, body 13px, chips 12px at 26px high with 8px spacing so each chip has a 44px tap area with its row padding.
- `DotGrid` has `role="img"` and "62 of 100 dots filled".
- Support badges use icon and word (↻ Reworded, 💭 Opinion).
- The sheet traps focus, closes on swipe down, Escape, or the scrim, and returns focus to the chip.

## 10. Build notes
- Reuse `pages/Research.tsx`. Under 768px render `research/MobileResearch.tsx` (new), which composes the same components with `compact`.
- `ui/Sheet.tsx` gets `side: "bottom" | "right"`. Desktop passes "right", phone passes "bottom".
- Build after 03, 04 and 05 work on desktop. API: nothing new.

## 11. Done when
- [ ] At 390×844 the verdict card, backtest line, two bubbles, support summary and guardrail line show with no clipping.
- [ ] 62 dots are filled. The band and the backtest sentence match desktop 04.
- [ ] Tapping "Q2 results, p.4" opens a bottom sheet with the highlighted passage.
- [ ] Scrolling shows Skeptic, Judge, findings and the paper add button.
- [ ] The Research tab is marked active. Back returns to Home.

## 12. Demo line
"On a phone the verdict comes first, the argument second, and every bubble still carries its receipts."
