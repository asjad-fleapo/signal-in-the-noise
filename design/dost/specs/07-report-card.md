# 07-report-card: Forecast ledger and backtest calibration

Frame: screens/07-report-card.html · Route: `/report-card` · Size: 1440×900

## 1. Purpose

"Are you any good?" is the fair question for anything that hands out chances. This screen is the honest answer: every forecast from the run is written down with a time stamp, nothing is ever erased, and the only accuracy figure on show is a clearly labelled backtest, because no live forecast has resolved yet.

The frame shows the state after the RBI shock at 15:42: four forecasts carry a v2, with v1 still visible and crossed out.

- Requirements served: 3 (Forecast: direction plus probability for all 40 stocks) and 8 (Guardrails: no invented track record, chances are not promises). It also feeds the submission itself, since the CSVs and the README block are the "forecast outputs" judges read.
- Scoring: Brier calibration (20%). All 40 forecasts are committed before the outcome, with versions, so they can be scored on 6 Jan 2027. The backtest chart shows calibration honestly: 0.236 against 0.250, a little over-confident above 60, and what we did about it. Portfolio (15%) through portfolio.csv. Engineering (10%) through the append-only design. Manipulation resistance (20%) indirectly: the ledger shows that only the verified shock produced revisions. The fake claim and the trick PDF wrote no rows.

## 2. Entry and exit

Arrive:
- Sidebar "Report card".
- 02-home: the "+32 more" row and the "All 40 are saved on the Report card" link.
- 12-shock-result-real: "Ledger v2 written, see the Report card".
- 04-research-verdict: the backtest calibration line links here.

Leave:
- Click a row: `/research/:ticker?tab=verdict` (04-research-verdict for HDFCBANK).
- "forecasts.csv" and "portfolio.csv": file downloads, the user stays on the page.
- "Copy README block" and "Copy": clipboard plus a toast, the user stays on the page.
- "Next 8" and the previous button: same page, `?page=2`.

## 3. Layout and components

Page: `apps/web/src/pages/ReportCard.tsx`. Main area 1160×768. The table is the hero.

Header row (50px): eyebrow "REPORT CARD · RUN #7 · SAVED 9 DEC 2026, 15:30 IST · LOOKS 4 WEEKS AHEAD", title "Every chance we gave today, kept forever" at 26px. On the right `ExportButtons` (`components/report/ExportButtons.tsx`): two `btn-sec` download links and one `btn-pri` "Copy README block", each 40px tall.

Body: two columns, 812px and 332px, gap 16px.

Left column, top to bottom:

1. `LedgerSummary` (`components/report/LedgerSummary.tsx`, props `summary`, 72px): five tiles, number at 28px with a 12.5px label under it. "40 Still open" (indigo number), "0 Results in", "52.4 Average, out of 100", "6 Jan Next result, 2027", "4 Revised today" (coral tile).
2. `AppendOnlyBanner` (`components/report/AppendOnlyBanner.tsx`, 54px): ink background, lock icon, bold "We never erase a forecast." followed by the rule text.
3. `LedgerTable` (`components/report/LedgerTable.tsx`, props `rows: LedgerRow[]`, `total`, `page`, `pageSize = 8`, `onPage`, `onOpen(ticker)`), a card of about 540px.
   - Columns and widths (px): ID 68 · Committed 90 · Stock 110 · Question 106 · Chance /100 104 · Range 68 · Receipts 74 · Status 66 · Version (rest, about 110).
   - Header row 33px, body rows about 56px, `table-layout: fixed`, cells vertically centred.
   - A revised row (`tr.rev`, warm tint) shows: Committed "15:42" with "v1 at 15:30" under it; Chance as old value in `.old` (struck through in coral) → new value at 18px bold indigo, plus a small ▼8 or ▲2; Range with the old band struck above the new band; Receipts count with "+1 new" under it; Version as `.old` "v1" → coral chip "v2", with the reason "RBI shock 15:42" under it.
   - An unrevised row shows: Committed "15:30" with "9 Dec" under it, one chance number, one band, the receipts count and a grey "v1" chip.
   - Status is a `vchip`: "OPEN" (indigo). Later "YES" (green, with a tick) and "NO" (grey, with a cross).
   - Pager row (40px): "Showing 8 of 40 · sorted by ID · open a row for its receipts and every version" on the left; previous button, "1 of 5", "Next 8" on the right.
   - `GuardrailLine` under the pager.

Right column:

1. `CalibrationCard` (`components/report/CalibrationCard.tsx`, prop `calibration: Calibration`, about 510px):
   - `BacktestTag` "BACKTEST" plus "Jan 2024 – Oct 2026 · 1,480 forecasts".
   - Title "When we said X, did X happen?".
   - `CalibrationChart` (`components/report/CalibrationChart.tsx`), inline SVG 304×210. Geometry is in Logic step 7.
   - Two tiles: "OUR SCORE (BRIER) 0.236" and "ALWAYS SAYING 50 0.250", numbers at 28px.
   - Read-out, 13px: "6% better than a coin flip (lower is better). We are a little too sure above 60, so the Judge pulls high chances back toward 50."
   - Caveat box (amber), 12px: "Caveat: Backtests can flatter. The language model may already know what happened after some past dates, so treat these as an upper bound. Live forecasts resolve from 6 Jan 2027."
2. `ReadmePreview` (`components/report/ReadmePreview.tsx`, prop `markdown: string`, about 135px): title "README block, preview", a "Copy" text button, and a dark monospace box (11px, 15px lines) with the first lines of the block. Each line is cut with an ellipsis, never wrapped.

## 4. Data

On load, in parallel through `useApi` (api-contract.md, endpoints 9, 10 and 11):

| Call | When | Feeds |
|---|---|---|
| `GET /api/ledger/summary` | load, and again after any shock finishes | the five tiles and the eyebrow run number |
| `GET /api/ledger?run=latest&limit=8&offset=0` | load, and on page change (`offset = (page − 1) × 8`) | the table |
| `GET /api/calibration/backtest` | load, cached for the session (static JSON) | the calibration card |
| `GET /api/export/readme` | load | the preview and both copy buttons |
| `GET /api/runs/latest` | already held by the shell | "saved 9 Dec 2026, 15:30 IST", "looks 4 weeks ahead" |

Field mapping:

| UI | Field |
|---|---|
| Still open | `summary.open` (40) |
| Results in | `summary.resolved` (0) |
| Average, out of 100 | `summary.avg_p_yes` (52.4), one decimal |
| Next result | `summary.next_resolution` ("2027-01-06" → "6 Jan" and "2027") |
| Revised today | `summary.revised` (4) |
| ID | `row.id` |
| Committed | `committed_at` of the latest version (HH:mm IST). Second line: "v1 at " + the first version's time when revised, else the date |
| Stock | company name (see the note below) and `row.ticker` |
| Question | `row.question` |
| Chance | `p_yes` of the version with `superseded === false`. The struck value is the previous version's `p_yes` |
| Range | `band` of the same two versions |
| Receipts | `row.source_count` |
| Status | `row.status` |
| Version | `version` and `reason` of the latest version |
| Chart dots | `calibration.buckets[]`: `said_mid`, `happened_pct`, `n` |
| Brier tiles | `calibration.brier`, `calibration.brier_baseline` |
| "6% better" | `calibration.skill_pct` |
| Read-out, caveat | `calibration.readout[lang]`, `calibration.caveat[lang]` |
| "Jan 2024 – Oct 2026 · 1,480 forecasts" | `calibration.from`, `.to`, `.n` |

`brier_live` in the summary is `null` until 6 Jan 2027. While it is `null` no live score is shown anywhere.

Used here but not in the contract yet (see the final report): `LedgerRow.name` ("HDFC Bank") for the Stock cell, and `versions[].source_count` for the "+1 new" line. Without them, show the ticker alone and drop "+1 new".

Refresh: no polling. If a shock finishes while this page is open (the shell knows from `/api/runs/latest` changing), refetch the summary and the ledger.

## 5. Logic

1. Append-only. The client never edits a forecast. There is no update or delete route, and `forecast_versions` has a trigger that raises on UPDATE and DELETE. A revision is a new row with `version + 1`, a `reason` and a `committed_at`. Details in `logic/forecast-and-calibration.md`.
2. Row model: `current = versions.find(v => !v.superseded)` and `prev = versions[versions.length − 2]`. A row is "revised" when `versions.length > 1`. With three or more versions the row shows only the previous one struck through, and the version cell reads "v1, v2 → v3". The full history is on the research page.
3. Delta mark: `current.p_yes − prev.p_yes`. Negative shows "▼8" in red, positive "▲2" in green, zero shows nothing. The arrow carries the meaning, colour only repeats it.
4. Order: by forecast id ascending (the server default). The first page therefore holds F-0281 to F-0288, which happen to include all four revised rows. Do not sort revised rows to the top by hand.
5. Pager: `pages = ceil(total / 8)` = 5. "Showing 8 of 40" is `rows.length` of `total`. The last page of another run could show fewer than 8.
6. Summary: the average is the mean of the latest `p_yes` across all 40. For the demo data it stays 52.4 after the shock. Take it from the API and never compute it in the client. `revised` counts forecasts whose latest version is above 1 and was committed today (IST).
7. Chart geometry (SVG 304×210): plot box x 40 to 290, y 12 to 172. Both axes run from 40 to 75. `x(v) = 40 + (v − 40) / 35 × 250`, `y(v) = 172 − (v − 40) / 35 × 160`. Grid lines and tick labels at 50, 60, 70. Diagonal from (40, 172) to (290, 12), dashed, labelled "perfect". The triangle under the diagonal is tinted coral and labelled "below the line = too sure". One dot per bucket at `(x(said_mid), y(happened_pct))`, radius `max(4, sqrt(n) / 2.2)`, joined by a 2.2px indigo line. Second note inside the plot: "bigger dot = more forecasts".

   | Bucket | said_mid | happened | n | x | y | r |
   |---|---|---|---|---|---|---|
   | 40–45 | 42.5 | 44 | 168 | 57.9 | 153.7 | 5.9 |
   | 45–50 | 47.5 | 46 | 301 | 93.6 | 144.6 | 7.9 |
   | 50–55 | 52.5 | 51 | 356 | 129.3 | 121.7 | 8.6 |
   | 55–60 | 57.5 | 55 | 287 | 165.0 | 103.4 | 7.7 |
   | 60–65 | 62.5 | 58 | 212 | 200.7 | 89.7 | 6.6 |
   | 65–70 | 67.5 | 61 | 104 | 236.4 | 76.0 | 4.6 |
   | 70+ | 72.5 | 63 | 52 | 272.1 | 66.9 | 4.0 |

   The 70+ bucket has `hi: null`. Use the API's `said_mid`. The 60–65 dot is coral and carries a dark callout, "said 60–65, happened 58 (n=212)". It is the bucket that HDFC Bank's first forecast (62) fell in.
8. Brier: `mean((p − outcome)²)` with p from 0 to 1. Baseline 0.250 is what you get by always saying 50. `skill_pct = round((0.250 − 0.236) / 0.250 × 100)` = 6. All of this is computed offline by `scripts/backtest.py`. The client only prints it.
9. Shrinkage read-out: the backtest shows over-confidence above 60, so the Judge's raw number is pulled toward 50 before it is committed (`p_yes` against `p_raw`, `logic/forecast-and-calibration.md`). This screen states the fact. The formula lives in the logic doc.
10. Exports. `forecasts.csv` has one row per version, so it holds 44 rows after the shock (40 plus 4). The README block comes from the server. The copy buttons copy the full text, not the cut-off preview.
11. Times are shown in IST whatever the browser time zone is (`timeZone: "Asia/Kolkata"`).

## 6. States

- Loading: tiles show `Skeleton` numbers, the table shows 8 skeleton rows of the same height (no layout jump), the chart box shows a grey panel. The banner and header render at once, since they are static.
- Before any run (`total === 0`): `StateCard` in place of the table, "No forecasts saved yet. Start a run from Home and all 40 will be written down here." Tiles show "0". The calibration card still shows, because it is static.
- Run in progress (`run.status === "running"`): tiles show the count so far and a line over the table reads "Run #8 is writing forecasts: 23 of 40". Rows appear as they are committed.
- No revisions: the "Revised today" tile shows 0 in neutral colours and no row is tinted.
- After resolution (from 6 Jan 2027): status chips become "YES" or "NO", "Results in" counts up, and a new "LIVE" tile shows `brier_live` beside the backtest. Until then the copy "Nothing here is scored until 6 Jan 2027" stays.
- Ledger request fails: the table area shows the error `StateCard` with "Try again". The calibration card and exports keep working, since they are separate requests.
- Calibration file missing (`404`): the card shows "Backtest not generated yet. Run scripts/backtest.py." and no numbers. Never show placeholder numbers.
- Export fails: toast "Couldn't make the file. Try again."
- Clipboard blocked: select the text in the preview and show the toast "Press ⌘C to copy".
- Stale prices do not matter here. The ledger shows committed forecasts, not live prices.

## 7. Interactions and copy

| Control | Action | EN | HI |
|---|---|---|---|
| Title | none | Every chance we gave today, kept forever | आज दी गई हर संभावना, हमेशा के लिए दर्ज |
| Tiles | none | Still open · Results in · Average, out of 100 · Next result, 2027 · Revised today | अभी खुले · नतीजे आए · औसत, 100 में से · अगला नतीजा, 2027 · आज बदले |
| Banner | none | We never erase a forecast. Forecasts are append-only. A revision adds a new version with a time stamp and a reason; the old one is never edited or deleted. You see it crossed out, right here. | हम कोई अनुमान मिटाते नहीं। हर बदलाव समय और कारण के साथ नया वर्शन जोड़ता है; पुराना न बदला जाता है, न हटाया जाता है। वह यहीं कटा हुआ दिखता है। |
| Column heads | none | ID · Committed · Stock · Question · Chance /100 · Range · Receipts · Status · Version | ID · दर्ज समय · शेयर · सवाल · संभावना /100 · दायरा · रसीदें · स्थिति · वर्शन |
| Question cell | none | Beats NIFTY 50 by 6 Jan 2027? | 6 जन 2027 तक NIFTY 50 से बेहतर? |
| Status chip | none | OPEN / YES / NO | खुला / हाँ / नहीं |
| Reason | none | RBI shock 15:42 | RBI झटका 15:42 |
| Row | open research | aria-label "Open HDFC Bank research" | "HDFC बैंक की रिसर्च खोलें" |
| Pager | page change | Showing 8 of 40 · Next 8 · 1 of 5 | 40 में से 8 दिख रहे हैं · अगले 8 · 5 में से 1 |
| Download 1 | `GET /api/export/forecasts.csv` | forecasts.csv | forecasts.csv |
| Download 2 | `GET /api/export/portfolio.csv` | portfolio.csv | portfolio.csv |
| Copy buttons | clipboard, toast "README block copied" | Copy README block · Copy | README ब्लॉक कॉपी करें · कॉपी |
| Chart title | none | When we said X, did X happen? | जब हमने X कहा, क्या X हुआ? |
| Brier tiles | none | Our score (Brier) · Always saying 50 | हमारा स्कोर (Brier) · हमेशा 50 कहने पर |
| Read-out | none | 6% better than a coin flip (lower is better). | सिक्का उछालने से 6% बेहतर (कम स्कोर अच्छा)। |
| Caveat | none | see the exact text in section 3 | बैकटेस्ट असल से बेहतर दिख सकते हैं। भाषा मॉडल को कुछ पुरानी तारीख़ों के बाद की बातें पहले से पता हो सकती हैं, इसलिए इन्हें ऊपरी सीमा मानिए। लाइव अनुमानों के नतीजे 6 जन 2027 से आएँगे। |

File names, the README block and ticker symbols are never translated. Download links are plain `<a href download>` elements pointing at the API, so they work without JavaScript.

## 8. Guardrails

- `GuardrailLine` under the table: "We teach, we don't tip. These are chances, not promises. Education, not investment advice. Nothing here is scored until 6 Jan 2027." The shell footer is in addition to it.
- Every accuracy number on this screen sits inside the card that carries the `BACKTEST` tag. Never show a live hit rate, a live Brier score or "x of y right" before forecasts resolve.
- The caveat text is always visible. It is never collapsed or hidden behind a tooltip.
- Do not rank stocks as "best" or "top picks". The table is ordered by ID on purpose. No "buy", "sell", "target price", "guaranteed" or "sure shot". No "tip", except inside "we don't tip".
- No control on this screen can change or remove a forecast.
- The README block says "Paper portfolio". Keep the word "Paper".

## 9. Accessibility and projector

- Key numbers are 28px (tiles and Brier). Current chances in the table are 18px bold. Body text is 13px or larger. The caveat and the guardrail line are 12px and 11.5px by design system rule.
- A real `<table>` with `<th scope="col">`. Rows are focusable links: Enter opens the research page.
- Struck-through values need a text alternative. Render `<span class="old" aria-label="was 62">62</span>`, and give the cell the label "54 out of 100, was 62, down 8".
- Never colour alone: revised rows have the tint and also the struck value, the arrow, the "v2" chip and the reason text. Status is a word. The highlighted chart dot has a callout label.
- The chart has `role="img"` and an `aria-label` that states the finding. Add a visually hidden table of the 7 buckets for screen readers.
- Contrast: struck grey (#8E88A2) on white is for the old value only. The current value is ink or indigo at full contrast.
- No motion on this screen apart from the toast.

## 10. Build notes

Create (web): `pages/ReportCard.tsx`, and in `components/report/`: `LedgerSummary.tsx`, `AppendOnlyBanner.tsx`, `LedgerTable.tsx`, `CalibrationCard.tsx`, `CalibrationChart.tsx`, `ReadmePreview.tsx`, `ExportButtons.tsx`. Reuse `ui/BacktestTag`, `ui/GuardrailLine`, `ui/Skeleton`, `ui/StateCard`, `ui/Toast`. Draw the chart by hand as SVG from the formulas above. Do not add a chart library.

Create (api):
- `routers/ledger.py`: `GET /api/ledger`, `GET /api/ledger/summary`, `GET /api/calibration/backtest` (reads `store/backtest.json`).
- `routers/export.py`: both CSVs and the README block. Use the `csv` module and `StreamingResponse` with `Content-Disposition: attachment`.
- `store/db.py`: the `forecast_versions` table with the no-update, no-delete trigger, and the `resolutions` table.
- `scripts/backtest.py`: writes `store/backtest.json` (buckets, Brier, read-out, caveat).

Build order: the table and trigger in the db → the ledger endpoints with seeded run #7 → `LedgerTable` with revised rows → summary and banner → calibration JSON and chart → exports.

Shortcuts allowed: commit a hand-made `backtest.json` with the seven buckets first and replace it when the real backtest has run (keep the BACKTEST tag and caveat either way). The pager can be a plain "Show all 40" expand. Skip the hidden bucket table.

Do not skip: the append-only trigger, the struck v1 next to v2, the BACKTEST tag and the caveat, working CSV downloads. Judges will open those files.

## 11. Done when

- [ ] `/report-card` shows the tiles 40, 0, 52.4, 6 Jan and 4 after the rate-hike shock has been run.
- [ ] The first page lists F-0281 to F-0288. HDFC Bank reads 62 struck → 54 ▼8, range 55–68 struck over 47–60, version v1 struck → v2, reason "RBI shock 15:42", committed 15:42.
- [ ] ICICI Bank 59 → 53, Reliance 58 → 57 and TCS 47 → 49 (▲2) show the same pattern. Infosys 55, Bharti Airtel 61, ITC 44 and Sun Pharma 52 show a single number and a grey v1.
- [ ] Before the shock is run, the same page shows no struck values and "Revised today" reads 0.
- [ ] Running the fake-fraud and trick-PDF scenarios adds no rows and no versions.
- [ ] Trying `UPDATE forecast_versions SET p_yes = 99` in the SQLite shell fails with the trigger error.
- [ ] "Next 8" shows F-0289 to F-0296 and the pager reads "2 of 5".
- [ ] Clicking the HDFC Bank row opens its research verdict.
- [ ] forecasts.csv downloads and has 44 data rows (40 v1 plus 4 v2) with the header from api-contract.md. portfolio.csv downloads.
- [ ] "Copy README block" puts the full Markdown block on the clipboard and shows a toast. The preview lines are cut with an ellipsis and do not wrap.
- [ ] The chart shows 7 dots, slightly under the dashed line from 55 upward, with the callout "said 60–65, happened 58 (n=212)". The tiles read 0.236 and 0.250.
- [ ] The BACKTEST tag and the full caveat are visible without scrolling. No live accuracy number is shown anywhere.
- [ ] Nothing scrolls or overflows at 1440×900.

## 12. Demo line

"This is our ledger. All 40 forecasts were written down at 15:30, and when the RBI news came in we did not overwrite anything: version one is still here, crossed out, next to version two and the reason. The only accuracy we show is a labelled backtest, 0.236 against a coin flip's 0.250, because nothing live resolves until 6 January."
