"""Walk-forward BACKTEST: forecasts, reliability, Brier, shrink slopes and the paper-portfolio backtest.

Spec: design/dost/logic/forecast-and-calibration.md §6 (and Hackathon shortcuts 2-3),
portfolio-and-risk.md §1-§6. Run from apps/api:

    ../../scripts/py -m scripts.backtest --baseline     # no model calls: the price-momentum rule
    ../../scripts/py -m scripts.backtest                # one cheap Judge call per stock-date (needs a key)

Steps, all from real daily closes (yfinance, auto-adjusted; ^NSEI for the index):
1. Forecast dates: every 28 days from 2 Jan 2024 (37 dates to 6 Oct 2026). For each date and stock, the
   base day is the last session strictly before the date; every feature uses closes up to the base day only.
2. Score: `--baseline` uses the no-LLM rule `p = 50 + 20 · r20`, clipped to [40, 60], where r20 is the
   stock's 20-day return minus NIFTY's, in percentage points (as on the price card). The LLM mode sends an
   anonymised price-feature card (no name, no calendar dates) to one cheap-tier Judge call via `app.llm`.
3. Outcome as in §1: 1 if the stock's return from the base day to the first session at least 28 days
   later beats NIFTY's (strictly), else 0.
4. Brier and reliability buckets on the raw numbers; `k_hi` / `k_lo` fitted through (50, 50) by weighted
   least squares; a walk-forward shrunk Brier (slopes fitted only on earlier dates, 0.6 for the first 12).
5. Paper portfolio with the live rules: size from the walk-forward shrunk chance, 10% position and 30%
   sector limits, 10% cash floor, 20 holdings, 1-point minimum trade, 0.1% costs, fills at the base-day
   close in whole shares, and the -8% drawdown stop (halve everything; release above -6% after 5 sessions).
6. Write `app/store/backtest.json` with `generated_at`, `model`, `git_sha` and `mode`.

Every figure is measured by running this script; nothing is copied from the design.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import shutil
import subprocess
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app import llm
from app.data import universe
from app.data.prices import download_history
from app.data.universe import IST
from app.forecast.brier import BASELINE, Bucket, brier, reliability, skill_pct
from app.forecast.calibrate import BACKTEST_PATH, K_DEFAULT, K_MAX, K_MIN, shrink
from app.llm.client import model_for

log = logging.getLogger("scripts.backtest")

Mode = Literal["llm", "baseline"]

FIRST_DATE = date(2024, 1, 2)
STEP_DAYS = 28
N_DATES = 37  # 2 Jan 2024 … 6 Oct 2026
HORIZON_DAYS = 28
WARMUP_DATES = 12  # walk-forward: use K_DEFAULT until this many dates have been scored
LOOKBACK = 252  # sessions of history used for the 52-week position
MIN_HISTORY = 61  # sessions needed for the 60-day return
NIFTY = "^NSEI"
LIVE_RESOLVES_FROM = "2027-01-06"
HISTORY_PERIOD = "5y"

BASELINE_SLOPE, BASELINE_LO, BASELINE_HI = 20.0, 40, 60

START_VALUE = 1_000_000.0
COST = 0.001
FLOOR_P, CAP_PCT = 52, 10.0
SECTOR_CAP, CASH_FLOOR, MIN_TRADE, MAX_HOLDINGS = 30.0, 10.0, 1.0, 20
STOP_PCT, RELEASE_PCT, RELEASE_DAYS = -8.0, -6.0, 5
RISK_FREE = 0.065
SESSIONS_PER_YEAR = 252

CAVEAT = {
    "en": "Backtests can flatter. The language model may already know what happened after some past dates, "
    "so treat these as an upper bound. Live forecasts resolve from 6 Jan 2027.",
    "hi": "बैकटेस्ट असल से बेहतर दिख सकते हैं। भाषा मॉडल को कुछ पुरानी तारीख़ों के बाद की बातें पहले से पता हो सकती हैं, "
    "इसलिए इन्हें ऊपरी सीमा मानिए। लाइव अनुमानों के नतीजे 6 जन 2027 से आएँगे।",
}

Closes = dict[str, list[tuple[date, float]]]  # symbol -> [(day, close)], oldest first


# ---- prices -----------------------------------------------------------------------------------


@dataclass
class Prices:
    """Daily closes on the NIFTY session calendar; a stock's missing day carries its last close forward."""

    days: list[date]
    nifty: list[float]
    stocks: dict[str, list[float | None]]  # None before the stock has any close

    @classmethod
    def from_closes(cls, closes: Closes) -> Prices:
        """Align every stock to the NIFTY calendar."""
        if NIFTY not in closes or not closes[NIFTY]:
            raise ValueError("no NIFTY 50 history: cannot run the backtest")
        days = [d for d, _ in closes[NIFTY]]
        stocks: dict[str, list[float | None]] = {}
        for symbol, series in closes.items():
            if symbol == NIFTY:
                continue
            by_day = dict(series)
            last: float | None = None
            aligned: list[float | None] = []
            for d in days:
                last = by_day.get(d, last)
                aligned.append(last)
            stocks[symbol.removesuffix(".NS")] = aligned
        return cls(days=days, nifty=[c for _, c in closes[NIFTY]], stocks=stocks)

    def index_before(self, d: date) -> int | None:
        """The last session strictly before `d`."""
        idx = None
        for i, day in enumerate(self.days):
            if day >= d:
                break
            idx = i
        return idx

    def index_on_or_after(self, d: date) -> int | None:
        """The first session on or after `d`."""
        return next((i for i, day in enumerate(self.days) if day >= d), None)


def load_closes(cache: Path | None, tickers: Sequence[str]) -> Closes:
    """Closes for `tickers` and ^NSEI: from the JSON cache if given and present, else one yfinance batch."""
    if cache is not None and cache.exists():
        raw = json.loads(cache.read_text(encoding="utf-8"))
        return {s: [(date.fromisoformat(d), float(c)) for d, c in rows] for s, rows in raw.items()}
    history = download_history([NIFTY, *(f"{t}.NS" for t in tickers)], period=HISTORY_PERIOD)
    closes = {s: [(date.fromisoformat(c["date"]), c["close"]) for c in rows] for s, rows in history.items()}
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        payload = {s: [(d.isoformat(), c) for d, c in rows] for s, rows in closes.items()}
        cache.write_text(json.dumps(payload), encoding="utf-8")
    return closes


# ---- features ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Features:
    """What is known about one stock at the base day: returns in %, volatility, 52-week position."""

    ticker: str
    sector: str
    ret: dict[int, float]  # window -> stock % return
    nifty_ret: dict[int, float]  # window -> NIFTY % return
    vol20: float  # annualised %
    pos52: float  # 0 = at the 52-week low, 100 = at the high
    sector20: float  # mean 20-day % return of the stock's sector peers (itself included)

    @property
    def rel20(self) -> float:
        """20-day return minus NIFTY's, in percentage points."""
        return self.ret[20] - self.nifty_ret[20]


def _pct(series: Sequence[float], i: int, days: int) -> float:
    return 100 * (series[i] / series[i - days] - 1)


def _stock_window(prices: Prices, ticker: str, i: int) -> list[float] | None:
    series = prices.stocks.get(ticker)
    if series is None or i < MIN_HISTORY - 1:
        return None
    window = series[max(0, i - LOOKBACK + 1) : i + 1]
    if len(window) < MIN_HISTORY or any(v is None for v in window[-MIN_HISTORY:]):
        return None
    return [v for v in window if v is not None]


def features_at(prices: Prices, i: int, tickers: Sequence[str]) -> dict[str, Features]:
    """Features for every stock with enough history at session `i` (data up to and including `i` only)."""
    nifty = prices.nifty[: i + 1]
    raw: dict[str, tuple[list[float], str]] = {}
    for t in tickers:
        window = _stock_window(prices, t, i)
        if window is not None:
            raw[t] = (window, universe.get(t).sector)
    by_sector: dict[str, list[float]] = defaultdict(list)
    for window, sector in raw.values():
        by_sector[sector].append(_pct(window, len(window) - 1, 20))
    out: dict[str, Features] = {}
    for t, (w, sector) in raw.items():
        last = len(w) - 1
        daily = [w[k] / w[k - 1] - 1 for k in range(last - 19, last + 1)]
        mean = sum(daily) / len(daily)
        vol = math.sqrt(sum((x - mean) ** 2 for x in daily) / (len(daily) - 1)) * math.sqrt(SESSIONS_PER_YEAR)
        lo, hi = min(w), max(w)
        out[t] = Features(
            ticker=t,
            sector=sector,
            ret={n: round(_pct(w, last, n), 2) for n in (5, 20, 60)},
            nifty_ret={n: round(_pct(nifty, len(nifty) - 1, n), 2) for n in (5, 20, 60)},
            vol20=round(100 * vol, 1),
            pos52=round(100 * (w[-1] - lo) / (hi - lo), 1) if hi > lo else 50.0,
            sector20=round(sum(by_sector[sector]) / len(by_sector[sector]), 2),
        )
    return out


def anonymised_card(f: Features) -> str:
    """The price-feature card the Judge sees: no company name, no calendar dates, sector only."""
    return (
        f"Company A ({f.sector}). Prices up to day 0.\n"
        f"Return, day -5 to 0: {f.ret[5]:+.2f}% (NIFTY 50 {f.nifty_ret[5]:+.2f}%)\n"
        f"Return, day -20 to 0: {f.ret[20]:+.2f}% (NIFTY 50 {f.nifty_ret[20]:+.2f}%)\n"
        f"Return, day -60 to 0: {f.ret[60]:+.2f}% (NIFTY 50 {f.nifty_ret[60]:+.2f}%)\n"
        f"20-day volatility (annualised): {f.vol20:.1f}%\n"
        f"Position in its 52-week range: {f.pos52:.0f} of 100 (0 = low, 100 = high)\n"
        f"Sector peers, day -20 to 0: {f.sector20:+.2f}%"
    )


# ---- scoring ----------------------------------------------------------------------------------


def baseline_p(f: Features) -> int:
    """The no-LLM rule: 50 + 20 · (20-day return vs NIFTY, in points), clipped to [40, 60]."""
    return int(round(min(max(50 + BASELINE_SLOPE * f.rel20, BASELINE_LO), BASELINE_HI)))


JUDGE_SYSTEM = (
    "You are the Judge on an education-only research desk for Indian large-cap stocks. You see only an "
    "anonymised price card. Estimate the chance, as an integer from 1 to 99, that the stock's total return "
    "beats the NIFTY 50 over the next 20 trading days. Most such chances sit close to 50: the edge from "
    "price history alone is small. Reply with JSON only."
)


class JudgeChance(BaseModel):
    """The Judge's raw chance for one backtest card."""

    p_raw: int = Field(ge=1, le=99)


Scorer = Callable[[list[tuple[str, Features]]], dict[str, int]]


def score_baseline(cards: list[tuple[str, Features]]) -> dict[str, int]:
    """Baseline chances keyed by card id."""
    return {key: baseline_p(f) for key, f in cards}


async def _score_llm(cards: list[tuple[str, Features]]) -> dict[str, int]:
    async def one(key: str, f: Features) -> tuple[str, int]:
        out = await llm.call("judge", "cheap", JUDGE_SYSTEM, anonymised_card(f), JudgeChance, run_id="backtest")
        return key, out.p_raw

    return dict(await asyncio.gather(*(one(k, f) for k, f in cards)))


def score_llm(cards: list[tuple[str, Features]]) -> dict[str, int]:
    """One cheap-tier Judge call per card through `app.llm` (cached, costed, cleaned)."""
    return asyncio.run(_score_llm(cards))


# ---- forecasts and outcomes -------------------------------------------------------------------


@dataclass(frozen=True)
class Forecast:
    """One backtest forecast: the raw chance, the outcome and where it sits in time."""

    date_index: int  # 0-36
    on: date  # the forecast date
    base: int  # session index of the base day
    ticker: str
    sector: str
    p_raw: int
    outcome: int


def forecast_dates(first: date = FIRST_DATE, n: int = N_DATES) -> list[date]:
    """Every 28 days from `first`: non-overlapping 4-week windows."""
    return [first + timedelta(days=STEP_DAYS * k) for k in range(n)]


def outcome_at(prices: Prices, ticker: str, base: int) -> int | None:
    """1 if the stock beat NIFTY 50 (strictly) from `base` to the first session 28+ days later; None if not out."""
    end = prices.index_on_or_after(prices.days[base] + timedelta(days=HORIZON_DAYS))
    series = prices.stocks.get(ticker)
    if end is None or series is None:
        return None
    start_px, end_px = series[base], series[end]
    if start_px is None or end_px is None:
        return None
    stock = end_px / start_px - 1
    index = prices.nifty[end] / prices.nifty[base] - 1
    return 1 if stock > index else 0


def build_forecasts(prices: Prices, tickers: Sequence[str], scorer: Scorer, dates: Sequence[date]) -> list[Forecast]:
    """Score every stock with history at every date whose outcome is known."""
    cards: list[tuple[str, Features]] = []
    meta: dict[str, tuple[int, date, int, Features, int]] = {}
    for k, d in enumerate(dates):
        base = prices.index_before(d)
        if base is None:
            continue
        for t, f in features_at(prices, base, tickers).items():
            result = outcome_at(prices, t, base)
            if result is None:
                continue
            key = f"{k}:{t}"
            cards.append((key, f))
            meta[key] = (k, d, base, f, result)
    chances = scorer(cards)
    out = []
    for key, _ in cards:
        k, d, base, f, result = meta[key]
        out.append(Forecast(k, d, base, f.ticker, f.sector, chances[key], result))
    return out


# ---- calibration ------------------------------------------------------------------------------


def _bounded(k: float) -> float:
    return round(min(max(k, K_MIN), K_MAX), 2)


def fit_slopes(buckets: Sequence[Bucket]) -> tuple[float, float]:
    """(k_hi, k_lo): weighted least squares through (50, 50), k = Σ n·x·y / Σ n·x², bounded to [0.4, 1.0].

    x = said_mid − 50, y = happened_pct − 50; k_hi over buckets with said_mid ≥ 50, k_lo over the rest.
    A side with no usable bucket keeps 0.6.
    """

    def fit(side: list[Bucket]) -> float:
        den = sum(b.n * (b.said_mid - 50) ** 2 for b in side)
        if den == 0:
            return K_DEFAULT
        return _bounded(sum(b.n * (b.said_mid - 50) * (b.happened_pct - 50) for b in side) / den)

    return fit([b for b in buckets if b.said_mid >= 50]), fit([b for b in buckets if b.said_mid < 50])


def shrunk_p(p_raw: int, k_hi: float, k_lo: float) -> int:
    """The shrunk chance as a published integer, 1-99."""
    return min(99, max(1, int(round(shrink(p_raw, k_hi, k_lo)))))


def walk_forward(forecasts: Sequence[Forecast]) -> dict[int, tuple[float, float]]:
    """Slopes for each date index, fitted only on earlier dates (0.6 until `WARMUP_DATES` dates are scored)."""
    slopes: dict[int, tuple[float, float]] = {}
    for k in sorted({f.date_index for f in forecasts}):
        past = [(f.p_raw, f.outcome) for f in forecasts if f.date_index < k]
        if len({f.date_index for f in forecasts if f.date_index < k}) < WARMUP_DATES:
            slopes[k] = (K_DEFAULT, K_DEFAULT)
        else:
            slopes[k] = fit_slopes(reliability(past))
    return slopes


def _readout(skill: int, mode: Mode, k_hi: float, over_hi: bool) -> dict[str, str]:
    if skill > 0:
        en, hi = f"{skill}% better than a coin flip (lower is better).", f"सिक्का उछालने से {skill}% बेहतर (कम स्कोर अच्छा)।"
    elif skill < 0:
        en = f"{-skill}% worse than a coin flip (lower is better)."
        hi = f"सिक्का उछालने से {-skill}% ख़राब (कम स्कोर अच्छा)।"
    else:
        en, hi = "Level with a coin flip (lower is better).", "सिक्का उछालने के बराबर (कम स्कोर अच्छा)।"
    if over_hi:
        en += f" High chances came true less often than said, so raw chances are pulled toward 50 (k = {k_hi:.2f})."
        hi += f" ऊँची संभावनाएँ कहे से कम बार सच हुईं, इसलिए कच्चे अंक 50 की ओर खींचे जाते हैं (k = {k_hi:.2f})।"
    if mode == "baseline":
        en += " Measured with the no-AI baseline rule (20-day price momentum), not the AI team."
        hi += " यह बिना-AI वाले आधार नियम (20 दिन का भाव रुझान) से मापा गया है, AI टीम से नहीं।"
    return {"en": en, "hi": hi}


def calibration_section(forecasts: Sequence[Forecast], mode: Mode) -> tuple[dict[str, Any], dict[str, Any]]:
    """The contract `Calibration` object and the extra measured figures (shrink, shrunk Brier, baseline)."""
    scored = [(f.p_raw, f.outcome) for f in forecasts]
    score = brier(scored)
    if score is None:
        raise ValueError("no forecast could be scored: check the price history")
    buckets = reliability(scored)
    k_hi, k_lo = fit_slopes(buckets)
    # Slopes fitted on the baseline rule say nothing about the Judge: ship the default (shortcut 3).
    shipped = (k_hi, k_lo) if mode == "llm" else (K_DEFAULT, K_DEFAULT)
    slopes = walk_forward(forecasts)
    shrunk = [(shrunk_p(f.p_raw, *slopes[f.date_index]), f.outcome) for f in forecasts]
    over_hi = any(b.said_mid >= 55 and b.happened_pct < b.said_mid for b in buckets if not b.hidden)
    calibration = {
        "label": "Backtest",
        "from": min(f.on for f in forecasts).isoformat(),
        "to": max(f.on for f in forecasts).isoformat(),
        "n": len(scored),
        "brier": score,
        "brier_baseline": BASELINE,
        "skill_pct": skill_pct(score),
        "buckets": [
            {"lo": b.lo, "hi": b.hi, "said_mid": int(round(b.said_mid)), "happened_pct": b.happened_pct, "n": b.n}
            for b in buckets
        ],
        "readout": _readout(skill_pct(score), mode, shipped[0], over_hi),
        "caveat": CAVEAT,
        "live_resolves_from": LIVE_RESOLVES_FROM,
    }
    extra = {
        "shrink": {"k_hi": shipped[0], "k_lo": shipped[1]},
        "shrink_fitted": {"k_hi": k_hi, "k_lo": k_lo},
        "brier_shrunk_walk_forward": brier(shrunk),
        "hidden_buckets": [{"lo": b.lo, "hi": b.hi, "n": b.n} for b in buckets if b.hidden],
        "dates": len({f.date_index for f in forecasts}),
    }
    return calibration, extra


# ---- portfolio simulation ---------------------------------------------------------------------


def size(p_yes: int) -> float:
    """portfolio-and-risk.md §1: 0 below 52, then 1.5 + 0.375 · (p − 50), capped at 10% of the book."""
    if p_yes < FLOOR_P:
        return 0.0
    return min(CAP_PCT, math.floor(10 * (1.5 + 0.375 * (p_yes - 50)) + 0.5) / 10)  # half up: 52 → 2.3


def target_book(chances: Mapping[str, int], sectors: Mapping[str, str]) -> dict[str, float]:
    """§3: highest chance first; each weight fits the sector room and the cash floor; ≥1.0%; at most 20."""
    targets: dict[str, float] = {}
    by_sector: dict[str, float] = defaultdict(float)
    invested = 0.0
    for ticker, p in sorted(chances.items(), key=lambda kv: (-kv[1], kv[0])):
        if len(targets) >= MAX_HOLDINGS:
            break
        sector = sectors[ticker]
        w = round(min(size(p), SECTOR_CAP - by_sector[sector], 100 - CASH_FLOOR - invested), 1)
        if w < MIN_TRADE:
            continue
        targets[ticker] = w
        by_sector[sector] += w
        invested += w
    return targets


@dataclass
class Book:
    """A paper book: cash and whole-share positions."""

    cash: float = START_VALUE
    qty: dict[str, int] = field(default_factory=dict)
    trades: int = 0
    costs: float = 0.0

    def value(self, px: Mapping[str, float]) -> float:
        """Cash plus holdings at `px`."""
        return self.cash + sum(q * px[t] for t, q in self.qty.items())

    def trade_to(self, ticker: str, new_qty: int, price: float) -> None:
        """Move a holding to `new_qty` shares at `price`, paying 0.1% of the traded value."""
        delta = new_qty - self.qty.get(ticker, 0)
        if delta == 0:
            return
        cost = COST * abs(delta) * price
        self.cash -= delta * price + cost
        self.costs += cost
        self.trades += 1
        if new_qty:
            self.qty[ticker] = new_qty
        else:
            self.qty.pop(ticker, None)


def rebalance(book: Book, targets: Mapping[str, float], px: Mapping[str, float], stop_active: bool) -> None:
    """§3 steps 3-4: trade differences of 1 point or more, sells first; no buys while the stop is active."""
    value = book.value(px)
    current = {t: 100 * q * px[t] / value for t, q in book.qty.items()}
    moves = [(t, targets.get(t, 0.0)) for t in sorted(set(current) | set(targets))]
    moves = [(t, w) for t, w in moves if abs(w - current.get(t, 0.0)) >= MIN_TRADE]
    for t, w in sorted(moves, key=lambda m: m[1] - current.get(m[0], 0.0)):  # sells (negative) first
        if w > current.get(t, 0.0) and stop_active:
            continue
        want = math.floor(w / 100 * value / px[t])
        held = book.qty.get(t, 0)
        if want > held:  # never spend cash the book does not have
            want = held + min(want - held, math.floor(book.cash / (px[t] * (1 + COST))))
        book.trade_to(t, want, px[t])


def _prices_on(prices: Prices, i: int, tickers: Sequence[str]) -> dict[str, float]:
    return {t: v for t in tickers if (v := prices.stocks[t][i]) is not None}


def simulate(
    prices: Prices, forecasts: Sequence[Forecast], slopes: Mapping[int, tuple[float, float]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Daily paper equity with rebalances on forecast base days and the drawdown stop; returns (equity, stats)."""
    plan: dict[int, dict[str, int]] = defaultdict(dict)
    sectors: dict[str, str] = {}
    for f in forecasts:
        plan[f.base][f.ticker] = shrunk_p(f.p_raw, *slopes[f.date_index])
        sectors[f.ticker] = f.sector
    first = min(plan)
    last = max(prices.index_on_or_after(prices.days[b] + timedelta(days=HORIZON_DAYS)) or b for b in plan)
    tickers = sorted(sectors)
    book, peak, stop_active, stop_since, stops = Book(), START_VALUE, False, 0, 0
    equity: list[dict[str, Any]] = []
    for i in range(first, last + 1):
        px = _prices_on(prices, i, tickers)
        if i in plan:
            rebalance(book, target_book(plan[i], sectors), px, stop_active)
        value = book.value(px)
        peak = max(peak, value)
        dd = 100 * (value / peak - 1)
        if not stop_active and dd <= STOP_PCT:  # §6: halve every position, refuse adds
            for t, q in list(book.qty.items()):
                book.trade_to(t, q // 2, px[t])
            stop_active, stop_since, stops = True, i, stops + 1
            value = book.value(px)
        elif stop_active and dd > RELEASE_PCT and i - stop_since >= RELEASE_DAYS:
            stop_active = False
        nifty = START_VALUE * prices.nifty[i] / prices.nifty[first]
        equity.append({"date": prices.days[i].isoformat(), "value": value, "nifty": nifty})
    stats = {"trades": book.trades, "costs_inr": round(book.costs), "drawdown_stops": stops}
    return equity, stats


# ---- metrics ----------------------------------------------------------------------------------


def sharpe(values: Sequence[float]) -> float:
    """portfolio-and-risk.md §5: annualised mean excess daily return over its std (6.5% risk-free)."""
    r = [values[k] / values[k - 1] - 1 for k in range(1, len(values))]
    if len(r) < 20:
        raise ValueError("Sharpe needs at least 20 daily returns")
    excess = [x - RISK_FREE / SESSIONS_PER_YEAR for x in r]
    mean = sum(excess) / len(excess)
    std = math.sqrt(sum((x - mean) ** 2 for x in excess) / (len(excess) - 1))
    return 0.0 if std == 0 else round(mean / std * math.sqrt(SESSIONS_PER_YEAR), 2)


def drawdowns(values: Sequence[float]) -> list[float]:
    """Percent below the running peak at each point (≤ 0)."""
    peak, out = values[0], []
    for v in values:
        peak = max(peak, v)
        out.append(round(100 * (v / peak - 1), 2))
    return out


def cagr(values: Sequence[float], start: date, end: date) -> float:
    """Compound annual growth in percent between two dates."""
    years = max((end - start).days, 1) / 365.25
    growth: float = math.pow(values[-1] / values[0], 1 / years)
    return round(100 * (growth - 1), 1)


def worst_month(equity: Sequence[Mapping[str, Any]]) -> float:
    """The worst calendar-month return in percent (the first month measured from the start value)."""
    month_end: dict[str, float] = {}
    for row in equity:
        month_end[row["date"][:7]] = row["value"]
    prev, worst = equity[0]["value"], 0.0
    for value in month_end.values():
        worst = min(worst, 100 * (value / prev - 1))
        prev = value
    return round(worst, 1)


def backtest_section(equity: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The contract `Backtest` object from the daily equity rows."""
    values = [row["value"] for row in equity]
    nifty = [row["nifty"] for row in equity]
    start, end = date.fromisoformat(equity[0]["date"]), date.fromisoformat(equity[-1]["date"])
    dd = drawdowns(values)
    return {
        "label": "Backtest",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "cagr_pct": cagr(values, start, end),
        "nifty_cagr_pct": cagr(nifty, start, end),
        "sharpe": sharpe(values),
        "nifty_sharpe": sharpe(nifty),
        "max_drawdown_pct": round(min(dd), 1),
        "worst_month_pct": worst_month(equity),
        "equity": [{"date": r["date"], "value": round(r["value"]), "nifty": round(r["nifty"])} for r in equity],
        "drawdown": [{"date": r["date"], "pct": d} for r, d in zip(equity, dd, strict=True)],
        "caveat": CAVEAT,
    }


# ---- the run ----------------------------------------------------------------------------------


def git_sha() -> str | None:
    """The current commit, short form, or None outside a git checkout."""
    git = shutil.which("git")
    if git is None:
        return None
    done = subprocess.run([git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False)  # noqa: S603 - fixed argv, no user input
    return done.stdout.strip() or None


@dataclass(frozen=True)
class Options:
    """Parsed command line."""

    mode: Mode
    out: Path
    prices_cache: Path | None


def run(prices: Prices, mode: Mode, scorer: Scorer, *, model: str | None, now: datetime) -> dict[str, Any]:
    """Every section of backtest.json from aligned prices and a scorer."""
    forecasts = build_forecasts(prices, universe.TICKERS, scorer, forecast_dates())
    calibration, extra = calibration_section(forecasts, mode)
    baseline = brier([(baseline_p_from(prices, f), f.outcome) for f in forecasts])
    equity, stats = simulate(prices, forecasts, walk_forward(forecasts))
    return {
        "generated_at": now.astimezone(IST).isoformat(timespec="seconds"),
        "mode": mode,
        "model": model,
        "git_sha": git_sha(),
        "rule": "baseline: p = clip(50 + 20 x (20-day return - NIFTY 20-day return, in points), 40, 60)"
        if mode == "baseline"
        else "llm: one cheap-tier Judge call per stock-date on an anonymised price card",
        "calibration": calibration,
        "backtest": backtest_section(equity),
        **extra,
        "baseline_rule_brier": baseline,
        "portfolio_stats": stats,
    }


def baseline_p_from(prices: Prices, f: Forecast) -> int:
    """The no-LLM rule's chance for an already scored forecast (to compare the Judge against it)."""
    return baseline_p(features_at(prices, f.base, [f.ticker])[f.ticker])


def parse_args(argv: Sequence[str] | None = None) -> Options:
    """`--baseline`, `--out PATH`, `--prices-cache PATH`."""
    parser = argparse.ArgumentParser(
        prog="python -m scripts.backtest",
        description="Walk-forward BACKTEST of the forecasts and the paper portfolio; writes backtest.json.",
    )
    parser.add_argument("--baseline", action="store_true", help="no model calls: score with the price-momentum rule")
    parser.add_argument("--out", type=Path, default=BACKTEST_PATH, help="where to write the JSON")
    parser.add_argument("--prices-cache", type=Path, default=None, help="read/write daily closes here (JSON)")
    args = parser.parse_args(argv)
    return Options(mode="baseline" if args.baseline else "llm", out=args.out, prices_cache=args.prices_cache)


def main(argv: Sequence[str] | None = None, *, closes: Closes | None = None, now: datetime | None = None) -> Path:
    """Run the backtest and write the JSON; returns its path."""
    opts = parse_args(argv)
    prices = Prices.from_closes(closes if closes is not None else load_closes(opts.prices_cache, universe.TICKERS))
    scorer: Scorer = score_baseline if opts.mode == "baseline" else score_llm
    model = None if opts.mode == "baseline" else model_for("cheap")
    try:
        result = run(prices, opts.mode, scorer, model=model, now=now or datetime.now(IST))
    except llm.LLMUnavailable as exc:
        log.error("no model available (%s): set the API key or run with --baseline", exc.detail)
        raise SystemExit(2) from exc
    opts.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cal = result["calibration"]
    log.info("%s: %d forecasts, Brier %.4f, shrink %s", opts.mode, cal["n"], cal["brier"], result["shrink"])
    return opts.out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
