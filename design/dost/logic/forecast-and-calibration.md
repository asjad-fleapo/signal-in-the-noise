# Forecast and calibration: the question, shrinkage, bands, ledger, Brier, backtest

Summary: each forecast answers one fixed yes/no question with an integer probability from 1 to 99. The Judge's raw number is shrunk toward 50 using slopes fitted on the walk-forward backtest, clamped by evidence count, and given a band from agent disagreement and evidence count. Forecasts live in an append-only, versioned SQLite ledger that exports CSV and a README block. A resolution job scores them on 6 Jan 2027. No live track record is shown before that date: all calibration on screen is labelled Backtest.
This is the Brier calibration criterion (20%). The append-only ledger is also what makes every other claim on screen auditable.

## Files

- `apps/api/agents/judge.py`: produces `p_raw`. `apps/api/forecast/calibrate.py` (new): `shrink()`, `clamp()`, `band()`.
- `apps/api/store/db.py`: `forecast_versions`, `resolutions`, the triggers. `apps/api/store/backtest.json`: static backtest output.
- `apps/api/scripts/backtest.py`: walk-forward backtest (offline). `apps/api/scripts/resolve.py` (new): resolution job.
- `apps/api/routers/{forecasts,ledger,export}.py`: api-contract §6, §9, §10, §11.
- Web: `pages/ReportCard.tsx`, `components/ui/{ChanceCard,DotGrid,BacktestTag}.tsx`, `components/report/{LedgerTable,ReliabilityChart}.tsx`.

## 1. The question

"Will {ticker} total return beat the NIFTY 50 over the next 4 weeks (20 trading days)?" UI short form: "Beats NIFTY 50 by 6 Jan 2027?"

| Term | Definition |
|---|---|
| Commit time | `committed_at` of the version, IST |
| Base date | the last completed NSE session at or before commit time. A commit at or after 15:30 IST uses the same day. Run #7 (9 Dec 2026, 15:30) has base date 9 Dec |
| Resolution date | base date + 28 calendar days, rolled forward to the next trading day if the market is closed. 9 Dec 2026 → 6 Jan 2027. "20 trading days" is the approximate length |
| Stock return | `adj_close(resolution) / adj_close(base) − 1` from yfinance `{T}.NS` with `auto_adjust=True` (dividends and splits included) |
| Index return | `close(resolution) / close(base) − 1` from `^NSEI` |
| Outcome | `1` if stock return > index return (strict), else `0` |

Known approximation: `^NSEI` is a price index, so the stock side includes dividends and the index side does not. Over 4 weeks the gap is about 0.1 point. State this in the README block. If the organisers define the benchmark differently, change only `resolve.py`.

Store `base_date`, `base_close`, `nifty_base_close` and `resolves_on` on every `forecast_versions` row at insert time, so resolution never depends on re-deriving them.

## 2. From Judge output to the published number (`calibrate.py`)

Inputs: `p_raw` (Judge), `p_bull`, `p_bear` (latest round), `E` = evidence count = number of distinct receipts cited by published claims (`Forecast.source_count`).

```python
def shrink(p_raw: int, k_hi: float, k_lo: float) -> float:
    k = k_hi if p_raw >= 50 else k_lo
    return 50 + k * (p_raw - 50)

def clamp(p: float, E: int, D: int) -> float:
    if E < 3:              lo, hi = 45, 55      # thin evidence: stay near the base rate
    elif E >= 8 and D <= 10: lo, hi = 25, 85    # many receipts and the team agrees
    else:                  lo, hi = 35, 75      # default
    return min(max(p, lo), hi)

def band(p_yes: int, D: int, E: int) -> tuple[int, int]:
    e_term = 2.0 if E < 4 else (1.0 if E < 8 else 0.5)
    h = min(max(2.0 + 0.25 * D + e_term, 4.0), 15.0)      # half-width in points
    return max(1, floor(p_yes - h)), min(99, floor(p_yes + h))

p_yes = int(round(clamp(shrink(p_raw, K_HI, K_LO), E, D)))    # then Field(ge=1, le=99)
```

`D = |p_bull − p_bear|`. If one side is missing, `D = 15`.

### Fitting the slopes

`backtest.py` fits two slopes through the point (50, 50) by weighted least squares over the reliability buckets, where `x = said_mid − 50`, `y = happened_pct − 50`, weight `n`:

```
k = Σ n·x·y / Σ n·x²        (k_hi over buckets with said_mid ≥ 50, k_lo over the rest)
```

With the design buckets (40–45 → 44, 45–50 → 46, 50–55 → 51, 55–60 → 55, 60–65 → 58, 65–70 → 61, 70+ → 63, mid of the last taken as 72.5) this gives `k_hi = 0.62` and `k_lo = 0.93`. The brief's rough figure was "around 0.75 above 60". The fitted value is stronger, and the fit is what ships. Because the backtest flatters (§6), never use a `k_hi` above the fitted value. Bound both to [0.4, 1.0]. The values are stored in `backtest.json` under `shrink: {k_hi, k_lo}` and read at startup. Missing file: `k_hi = k_lo = 0.6`.

### Worked examples (design data)

| Stock | p_bull | p_bear | D | E | p_raw | shrink | p_yes | band |
|---|---|---|---|---|---|---|---|---|
| HDFCBANK v1 | 76 | 62 | 14 | 6 | 69 | 61.8 | 62 | [55, 68] |
| HDFCBANK v2 (after RBI hike) | 63 | 49 | 14 | 7 | 56 | 53.7 | 54 | [47, 60] |
| ICICIBANK v1 → v2 | | | | | 64 → 55 | 58.7 → 53.1 | 59 → 53 | |
| RELIANCE v1 → v2 | | | | | 63 → 61 | 58.1 → 56.8 | 58 → 57 | |
| TCS v1 → v2 | | | | | 47 → 49 | 47.2 → 49.1 | 47 → 49 | |
| BHARTIARTL | | | | | 68 | 61.2 | 61 | |
| ASIANPAINT | | | | | 40 | 40.7 | 41 | |

Band for HDFCBANK: `h = 2.0 + 0.25·14 + 1.0 = 6.5`, so `[floor(55.5), floor(68.5)] = [55, 68]`. After the shock `E = 7` keeps `e_term = 1.0` and the band is `[47, 60]`.

Why shrink at all: with a Brier skill of about 6% over a coin flip, an over-confident 70 costs more when wrong than it earns when right. Shrinking toward 50 is the single cheapest way to improve the expected Brier score.

### The calibration chip (`Research.calibration_note`)

Look up the backtest bucket that contains the published `p_yes` (62 → "60–65") and return `{bucket: "60–65", said_mid: 62.5, happened_pct: 58, n: 212}`. UI text: "Backtest: when we said 60–65, it happened 58 times in 100 (n=212)". The buckets are of raw backtest numbers before shrinkage, so the chip is a conservative reference. Always render it with the BACKTEST tag.

## 3. The ledger (append-only, versioned)

```sql
CREATE TABLE forecast_versions (
  forecast_id TEXT NOT NULL, version INTEGER NOT NULL, run_id INTEGER NOT NULL, ticker TEXT NOT NULL,
  p_yes INTEGER NOT NULL CHECK (p_yes BETWEEN 1 AND 99), p_raw INTEGER NOT NULL,
  band_lo INTEGER NOT NULL, band_hi INTEGER NOT NULL, reason TEXT, committed_at TEXT NOT NULL,
  question TEXT NOT NULL, source_count INTEGER NOT NULL, base_date TEXT NOT NULL, base_close REAL NOT NULL,
  nifty_base_close REAL NOT NULL, resolves_on TEXT NOT NULL,
  PRIMARY KEY (forecast_id, version));
CREATE TRIGGER fv_no_update BEFORE UPDATE ON forecast_versions BEGIN SELECT RAISE(ABORT, 'forecasts are append-only'); END;
CREATE TRIGGER fv_no_delete BEFORE DELETE ON forecast_versions BEGIN SELECT RAISE(ABORT, 'forecasts are append-only'); END;
CREATE TRIGGER fv_seq BEFORE INSERT ON forecast_versions
  WHEN NEW.version != COALESCE((SELECT MAX(version) FROM forecast_versions WHERE forecast_id = NEW.forecast_id), 0) + 1
  BEGIN SELECT RAISE(ABORT, 'version must be previous + 1'); END;
CREATE TRIGGER fv_closed BEFORE INSERT ON forecast_versions
  WHEN EXISTS (SELECT 1 FROM resolutions WHERE forecast_id = NEW.forecast_id)
  BEGIN SELECT RAISE(ABORT, 'forecast already resolved'); END;
```

Rules:
1. `forecast_id = "F-{run_id*40 + universe_index + 1:04d}"`. A full run creates 40 new ids at version 1, `reason = NULL`. A shock adds version N+1 to existing ids with a reason such as "RBI shock 15:42".
2. A revision keeps `base_date`, `base_close`, `nifty_base_close` and `resolves_on` from version 1. The question does not move.
3. "Current" forecast = highest version per id in the latest committed full run. `Forecast.prev` = the version before it. `LedgerRow.versions[].superseded` is true for all but the last.
4. `status` is not stored on the version row. It is derived: `open` if no `resolutions` row, else `resolved_yes` / `resolved_no`.
5. No revision is accepted on or after `resolves_on` (application check), or after resolution (trigger).
6. There is no API route that updates or deletes. Even a direct SQL mistake in our own code hits the trigger.
7. `GET /api/ledger/summary`: `open`, `resolved`, `avg_p_yes` (mean of current versions, one decimal: 52.4), `next_resolution`, `brier_live` (null until at least one resolution), `revised` (ids with version > 1: 4).

## 4. Resolution job (`scripts/resolve.py`, also triggered lazily)

Run by hand (`python -m scripts.resolve`) or lazily by `GET /api/ledger/summary` when today (IST) is after a `resolves_on` and after 16:00.

1. Select forecast ids with no `resolutions` row and `resolves_on ≤ today`.
2. Fetch adjusted closes for each ticker and `^NSEI` from `base_date` to `resolves_on` in one yfinance batch. If the resolution date has no bar yet, skip and try later.
3. Compute `stock_return`, `nifty_return`, `outcome`. Insert `resolutions(forecast_id, resolved_at, outcome, stock_return, nifty_return)`. The table has the same no-update, no-delete triggers.
4. Recompute live Brier (§5).

Which version is scored: the latest version committed before `resolves_on`. The CSV carries every version, so anyone can also score version 1. Report both: "Brier (final versions)" and "Brier (first versions)".

## 5. Brier score and reliability buckets

```
Brier = mean over forecasts of (p_yes/100 − outcome)²        baseline: always 50 → 0.25
skill_pct = round(100 · (1 − Brier / 0.25))                  0.236 → 6
```

Buckets: `[40,45) [45,50) [50,55) [55,60) [60,65) [65,70) [70,∞)` plus `[0,40)` if non-empty. For each: `said_mid` (bucket midpoint, or the mean forecast in the bucket for the open-ended ones), `happened_pct = 100 · mean(outcome)`, `n`. Hide buckets with `n < 20` from the chart (list them in a footnote).

Live Brier on screen: `brier_live` stays null and the UI shows "Live score starts 6 Jan 2027" until resolutions exist. With fewer than 40 resolved forecasts, show the number with "n = {n}, too few to judge".

## 6. Walk-forward backtest (`scripts/backtest.py`, offline, output committed)

Design: 37 forecast dates, one every 4 weeks from 2 Jan 2024 to 6 Oct 2026 (non-overlapping 28-day windows), 40 stocks, 1,480 forecasts.

For each date `d` and stock:
1. Build an evidence card from data dated strictly before `d`: price features from yfinance (5/20/60-day return vs NIFTY, 20-day volatility, distance from 52-week high, sector 20-day return), the most recent RBI policy stance known at `d` (a small hand-made table of policy dates and decisions), and the latest quarterly result headline numbers from a bundled table if available.
2. Anonymise to reduce leakage: replace the company name with "Company A (large private bank)", express dates as "day 0, day −20", and give no calendar year.
3. One cheap-tier Judge call with the live Judge prompt, returning `p_raw`. No debate (cost: 1,480 calls, cached in `llm_cache`).
4. Outcome from prices as in §1.

Then:
5. Compute buckets and Brier on `p_raw`. Fit `k_hi`, `k_lo` walk-forward: for date `i`, fit on dates before `i` (use 0.6 for the first 12 dates). Report Brier of the raw numbers as the headline (design figure 0.236) and Brier after walk-forward shrinkage as a second figure.
6. Portfolio backtest with the live rules (portfolio-and-risk.md): rebalance at each date, costs 0.1%, limits and drawdown stop applied. Output `Backtest` JSON.
7. Write `store/backtest.json`: the `Calibration` object, the `Backtest` object, `shrink`, plus `generated_at`, `model`, `git_sha`.

Leakage caveat (always shown next to the numbers, EN and HI): "Backtests can flatter. The language model may already know what happened after some past dates, so treat these as an upper bound. Live forecasts resolve from 6 Jan 2027." Anonymising helps but does not remove this, and forecasts dated after the model's training cutoff are the only clean ones: report their count and Brier separately if there are at least 200.

Sanity baseline: also compute the Brier of a no-LLM rule (`p = 50 + 20·(20-day relative return)`, clipped to [40, 60]). If the LLM does not beat it, say so on Behind the scenes.

## 7. Exports

- `forecasts.csv`: one row per version, columns exactly as api-contract §11. `committed_at_ist` formatted `2026-12-09 15:30`. `status` and `outcome` are per forecast id, repeated on each version row. Sorted by `forecast_id, version`.
- `portfolio.csv`: one row per date and holding (portfolio-and-risk.md §7).
- README block (`/api/export/readme`, text/markdown), generated from the database:

```
## Forecast outputs (run #7, 9 Dec 2026 15:30 IST, horizon 4w, resolves 6 Jan 2027)
Question: will the stock's total return beat the NIFTY 50 (^NSEI) over the next 4 weeks?
| Stock | P(beat NIFTY 50) | Band | Version |
| HDFCBANK | 54% | 47–60 | v2 (RBI shock 15:42, v1 was 62%) |
... 40 rows ...
Append-only ledger: forecasts.csv holds every version. Live Brier: pending (first resolution 6 Jan 2027).
Backtest (Jan 2024 – Oct 2026, 1,480 forecasts): Brier 0.236 vs 0.250 coin flip. Backtests can flatter, see caveat.
## Paper portfolio (live since 9 Dec 2026): ₹10,01,240 · backtest Sharpe 1.18 · max DD −7.2%
```

## Hackathon shortcuts

1. The ledger table, triggers, shrink, clamp, band and CSV export must ship first. They are small.
2. The backtest may use the price-features card only (no filings table) and 1 call per stock-date. Run it once, commit the JSON.
3. If the backtest cannot be run before the deadline, do not ship the design figures as if measured: `GET /api/calibration/backtest` returns the no-LLM baseline backtest (pure code, minutes to run) labelled as such, and `k_hi = k_lo = 0.6`.
4. `resolve.py` is needed only on 6 Jan 2027, but write it now so the README can state how scoring works. Lazy trigger is optional.
5. Post-cutoff sub-sample reporting is optional.
6. Reliability chart may be plain SVG circles on a diagonal, no chart library.

## Must not get wrong

- `p_yes` is an integer 1 to 99 everywhere: API, UI, CSV. Round once, in `calibrate.py`.
- Never UPDATE or DELETE a forecast row. A shock inserts version N+1 with a reason and a timestamp.
- Never show a live Brier, hit rate or "track record" before forecasts resolve. Every calibration number before then carries the BACKTEST tag and the caveat.
- The numbers in `backtest.json` come from running the script. The figures in the brief (0.236, the buckets, 1.18) are design placeholders, and so are the `k` values derived from them: refit after the real run.
- A revision never changes the base date, base prices or resolution date.
- Strict inequality for the outcome, and the same price source for base and resolution.
- All 40 stocks are scored. Dropping low-confidence names from the ledger would be cherry-picking.
- The band is derived from `D` and `E`, not typed in. It must contain `p_yes`.
