# Portfolio and risk: sizing, limits, fills, Sharpe, drawdown, stress tests

Summary: a paper-only book that starts with ₹10,00,000 on 9 Dec 2026. Position size comes from the published probability with an edge-scaled rule (62 → 6%, 54 → 3%, nothing below 52). Three hard limits apply: position 10%, sector 30%, drawdown stop −8% from peak. Trades fill at a daily close from yfinance with a 0.1% cost. Sharpe and drawdown are computed from the daily equity series. Stress tests are linear factor shocks (market beta, rate, USD/INR, sector). Live and backtest results are always shown separately.
This is the portfolio criterion (15%, Sharpe and drawdown), and it is where a wrong forecast is stopped from doing large damage.

## Files

- `apps/api/portfolio/sizing.py`: `size(p_yes)`, `target_book()`, `resize_after_shock()`.
- `apps/api/portfolio/limits.py`: `check_trade()`, `limits_view()`, drawdown state.
- `apps/api/portfolio/book.py`: positions, queued trades, fills, `catch_up()` mark-to-market.
- `apps/api/portfolio/metrics.py`: Sharpe, drawdown, `Portfolio` assembly.
- `apps/api/portfolio/stress.py`: betas, factor tables, presets, de-risk plan.
- `apps/api/routers/portfolio.py`: api-contract §16 to §19. Tables `positions`, `trades`, `equity`.
- Web: `pages/{Portfolio,WhatIf}.tsx`, `components/ui/Meter.tsx`, `components/portfolio/{HoldingsTable,EquityChart,StressCard,DeRiskPlan}.tsx`.

## 1. Sizing from probability (`sizing.size`)

```python
FLOOR_P, CAP_PCT = 52, 10.0
def size(p_yes: int) -> float:                 # percent of portfolio value
    if p_yes < FLOOR_P: return 0.0
    return round(min(CAP_PCT, 1.5 + 0.375 * (p_yes - 50)), 1)
```

| p_yes | 51 | 52 | 54 | 55 | 58 | 59 | 61 | 62 | 70 | 73+ |
|---|---|---|---|---|---|---|---|---|---|---|
| weight % | 0 | 2.3 | 3.0 | 3.4 | 4.5 | 4.9 | 5.6 | 6.0 | 9.0 | 10.0 |

Why this shape: the weight grows with the edge over a coin flip, and the edge here is small and uncertain, so the slope is gentle and nothing is held at or near 50. Long only, no leverage, no shorting (a low probability means "do not hold", not "bet against").

`Verdict.suggested_weight_pct = min(size(p_yes), room under position and sector limits)`. `suggested_weight_reason` is a plain sentence: "62 in 100 is a modest edge, so a modest size: 6% of practice money."

## 2. Limits (`limits.py`)

| Key | Limit | `near` when | `breach` when | Enforced |
|---|---|---|---|---|
| `position` | 10% per stock | largest ≥ 9% | > 10% | on every trade, and by trimming on the next rebalance if drift pushes a holding over |
| `sector` | 30% per sector | largest ≥ 27% | > 30% | same |
| `drawdown` | −8% from peak | ≤ −6% | ≤ −8% | de-risk rule (§6), new adds refused while active |

Other constants: cash floor 10%, minimum trade 1.0 point of portfolio weight (smaller changes are skipped to save costs), at most 20 holdings.

`check_trade(ticker, target_weight_pct)` for `POST /api/portfolio/paper-trades`:
1. Unknown ticker or `forecast_id` that is not the current version: 422 `stale_forecast`.
2. Drawdown stop active and target > current: 422 `drawdown_stop`, `max_allowed_pct = current`.
3. `max_pos = 10`. `max_sector = 30 − (sector weight excluding this ticker)`. `max_cash = current + cash_pct − 10`. `max_allowed_pct = round(min(max_pos, max_sector, max_cash), 1)`.
4. Target above `max_allowed_pct`: 422 with code `limit_position` or `limit_sector` (whichever bound first) and the plain detail "Banking is at 27% of the 30% limit, so the most we can add is 3%." Nothing is clamped silently.
5. Otherwise queue the trade (§4) and return the updated `Portfolio`.

The server does not require `target ≤ size(p_yes)`. The UI pre-fills the suggested size and warns when the user goes above it.

## 3. Building and rebalancing the book (`sizing.target_book`)

Run after every committed full run:
1. Take the 40 current forecasts, sort by `p_yes` descending.
2. For each: `w = size(p_yes)`. Reduce `w` to fit the sector room and the cash floor. Skip if below 1.0%. Stop at 20 holdings.
3. Compare with current weights. Create a trade for each difference of 1.0 point or more. Sells first, then buys.
4. If the drawdown stop is active, create no buys.

After a shock (`resize_after_shock(diffs)`), de-risk only:
```python
for d in diffs:                                   # only tickers currently held
    s_old, s_new = size(d.before), size(d.after)
    if s_old == 0 or s_new >= s_old: continue     # increases wait for the next full run
    target = round(current_w * s_new / s_old, 1)
    if current_w - target >= 1.0: queue_trim(ticker, target, reason=f"{label} {hhmm}")
```
With the design book this gives HDFCBANK 6.0 → 3.0, ICICIBANK 7.5 → 4.0, RELIANCE unchanged (the change would be under 1 point), so Banking goes 27% → 20.5%, shown as 21%. After trims, re-check all three limits and re-run the four stress presets (`stress_rerun: true`).

Asymmetry on purpose: bad news cuts size at once, good news waits for a full re-read. This protects drawdown, which is scored, and stops a cleverly planted "good news" item from buying anything.

## 4. Paper fills (`book.py`)

1. A trade is a row in `trades` with `status = "queued"`, `from_pct`, `to_pct`, `reason`, `created_at`.
2. Fill price = the adjusted daily close of the fill date from yfinance `{T}.NS`. Fill date: the same day if the trade was created before 15:30 IST on a trading day, otherwise the next trading day. The first book on 9 Dec is committed with run #7 at the close and fills at the 9 Dec close.
3. Quantity: `qty = floor(to_pct/100 · portfolio_value / price)` minus current qty (whole shares). Cost = 0.1% of traded value, taken from cash. `positions(ticker, qty, avg_price)` is updated (average price changes on buys only).
4. `Portfolio.holdings[].weight_pct` shows filled weights. Queued trades appear in `Portfolio.trades` with reason text ending "fills at the close on 10 Dec". The limit meters use post-trade weights (filled + queued) so a breach can never be queued.
5. There is no scheduler. `book.catch_up()` runs at the start of every `GET /api/portfolio`: fill queued trades whose fill date has a close, then append one `equity(date, value, nifty)` row per missing trading day (value = cash + Σ qty · close, `nifty` = ^NSEI close rebased to ₹10,00,000 on 9 Dec). It is idempotent and takes a lock.
6. Price fetch failure: keep the last equity row, set `stale` on the market strip, do not fill.

`portfolio.csv` columns as in api-contract §11: one row per date and holding from the `equity` history plus positions on that date.

## 5. Metrics (`metrics.py`)

```python
r = equity.value.pct_change().dropna()                 # daily returns
excess = r - 0.065 / 252                               # risk-free 6.5% a year
sharpe = None if len(r) < 20 else round(excess.mean() / excess.std(ddof=1) * 252 ** 0.5, 2)
peak = equity.value.cummax()
drawdown_pct = round(100 * (equity.value.iloc[-1] / peak.iloc[-1] - 1), 1)     # current, ≤ 0
max_drawdown_pct = round(100 * (equity.value / peak - 1).min(), 1)
```

- `Portfolio.sharpe = null` and `sharpe_ready_in_days = 20 − len(r)` until 20 daily returns exist. The UI says "Sharpe needs 20 trading days". Never annualise 1 to 19 days.
- `day` = number of equity rows. Day 1 of the design data: value ₹10,01,240, +0.12%, drawdown 0.0% from peak.
- `nifty_change_pct` = ^NSEI change since 9 Dec close. The same Sharpe formula on `equity.nifty` gives the index comparison in the backtest.
- Live figures carry the LIVE tag. Backtest figures (CAGR 14.2% vs 11.6%, Sharpe 1.18 vs 0.84, max dip −7.2%, worst month −4.1% in the design data) come only from `store/backtest.json` and carry the BACKTEST tag and caveat.

## 6. Drawdown stop and de-risk rule

Trigger: after `catch_up()`, `drawdown_pct ≤ −8.0`.
1. Queue trims that halve every position (`to_pct = from_pct / 2`), reason "Drawdown stop −8%". Halving from any invested level up to 90% leaves cash at 55% or more, which satisfies the "cash at least 30%" requirement.
2. Set `drawdown_state = "active"` (a row in a small `kv` table). While active: adds are refused (422 `drawdown_stop`), rebalances create no buys.
3. Release when drawdown is above −6% and at least 5 trading days have passed. The next full run then rebuilds the book by §3.
4. The peak is never reset.

## 7. Stress tests (`stress.py`)

Model: each holding's shocked return in percent is a sum of four linear terms.

```python
def stock_return(h, s):    # s = {nifty_pct, repo_bps, usdinr_pct, sector: {name: pct}}
    r  = beta[h.ticker] * s.get("nifty_pct", 0)
    r += RATE_SENS.get(h.sector, -1.0) * s.get("repo_bps", 0) / 25
    r += FX_SENS.get(h.sector, 0.0)   * s.get("usdinr_pct", 0)
    for name, pct in s.get("sector", {}).items():
        r += pct if h.sector == name else SPILL * beta[h.ticker] * pct
    return r
portfolio_pct = round(sum(h.weight_pct * stock_return(h, s) for h in holdings) / 100, 1)    # cash contributes 0
```

- `beta`: slope of daily stock returns on `^NSEI` daily returns over the last 250 trading days (`cov / var`), clipped to [0.4, 1.8], default 1.0 on failure. Computed once per full run and cached.
- `usdinr_pct` is the percent rise in USD/INR. The UI preset "INR −5%" (rupee weakens 5%) sends `usdinr_pct: +5`.
- `SPILL = 0.09`: other sectors move a little with a sector shock.

Default sensitivity tables (percent return per unit). They are judgement-based starting values, stated as such on the What-if screen:

| Sector | `RATE_SENS` per +25 bps repo | `FX_SENS` per +1% USD/INR |
|---|---|---|
| Banking | −3.4 | 0 |
| Financials | −3.8 | 0 |
| Auto | −2.4 | −0.15 |
| Capital goods, Power | −1.9 | 0 |
| Consumer, Metals, Cement | −1.6 | 0 (Metals +0.10) |
| Energy, Telecom | −1.2 | 0 (Energy +0.10) |
| FMCG | −0.8 | 0 |
| IT | −0.5 | +0.70 |
| Pharma | −0.5 | +0.40 |

Presets (`GET /api/portfolio/stress`):

| key | label | shocks | Design book result |
|---|---|---|---|
| `repo_50` | Repo +50 bps | `{repo_bps: 50}` | −3.1% |
| `nifty_10` | NIFTY −10% | `{nifty_pct: -10}` | −8.4%, crosses the stop |
| `it_15` | IT sector −15% | `{sector: {"IT": -15}}` | −2.9% |
| `inr_5` | INR −5% | `{usdinr_pct: 5}` | +0.6% |

Check: with the design book (RELIANCE 9.2, INFY 8.1, ICICIBANK 7.5, LT 7.4, BHARTIARTL 6.8, HDFCBANK 6.0, SUNPHARMA 5.6, TCS 5.0, ITC 4.2, others 22.2 as SBIN 5.0, AXISBANK 4.5, KOTAKBANK 4.0, MARUTI 3.2, NTPC 3.0, TITAN 2.5, cash 18) and betas RELIANCE 1.10, INFY 0.95, ICICIBANK 1.15, LT 1.20, BHARTIARTL 0.90, HDFCBANK 1.00, SUNPHARMA 0.70, TCS 0.85, ITC 0.75, SBIN 1.30, AXISBANK 1.25, KOTAKBANK 1.00, MARUTI 1.05, NTPC 0.95, TITAN 1.10, the formula gives −3.10, −8.38, −2.94, +0.59. Keep this book and beta set as `fixtures/portfolio/design_book.json` to check the code by running it. With live betas and the real book the numbers will differ, and the screen shows the computed ones.

`StressResult.worst` = the 3 holdings with the lowest `stock_return`. `breaches_stop` = `current drawdown_pct + portfolio_pct ≤ −8.0`.

De-risk plan when `breaches_stop` (what-if only, nothing is traded):
```python
L = abs(portfolio_pct + drawdown_pct)                     # total loss from peak under the scenario, 8.4
g = min(7.0 / L, 70.0 / invested_pct)                     # land at −7% (1 point of buffer) and cash ≥ 30%
plan = [{ticker, from_pct: w, to_pct: round(w * g, 1)} for each holding]
```
Design book: `g = min(0.833, 0.854) = 0.833`, cash 18% → 31.7%, scenario loss −8.4% → −7.0%. `plan_text`: "If the market fell 10%, practice money would drop 8.4%, past our −8% stop. Trimming every holding by about a sixth (cash 18% → 32%) keeps the drop near −7%." The screen offers "Apply to practice portfolio", which calls `POST /api/portfolio/paper-trades` once per row.

Custom scenario (`POST /api/portfolio/stress`): validate ranges `nifty_pct` in [−30, 30], `repo_bps` in [−200, 200], `usdinr_pct` in [−20, 20], sector values in [−50, 50], unknown sector names rejected with 422. Terms add up.

## Hackathon shortcuts

1. `size()`, `check_trade()`, the three limit meters and `resize_after_shock()` must ship: they are on stage in the rate-hike scenario.
2. Fills may be immediate at the last available close (no queue) if the queue is not ready. Label trades "filled at the last close" and say so in the README.
3. Betas may be loaded from a JSON computed once on 9 Dec instead of per run.
4. Sensitivity tables stay hand-set. A regression-based version is out of scope.
5. Drawdown stop release logic may be manual (a script) since it cannot trigger in the first days unless the market falls sharply. The trigger and the refusal of adds must exist.
6. `portfolio.csv` may list only end-of-day rows for dates since 9 Dec.

## Must not get wrong

- Paper only. No broker, no order routing, no real-money wording anywhere.
- The server refuses trades that break a limit and says the most it would allow. It never clamps silently and never lets a breach be queued.
- Sharpe is null until 20 daily returns exist. Live and backtest numbers never share a tile without their tags.
- Fills use a close that exists in the price data, with the 0.1% cost. No fills at prices from before the decision was made, except the opening book at the run's own close.
- A shock can only reduce positions. Increases happen at the next full run.
- Stress results are computed from the current book and betas, not copied from the brief.
- The drawdown peak is the highest equity value ever recorded and is never reset.
- Weights always add up: Σ holdings + cash = 100% (within 0.1).
