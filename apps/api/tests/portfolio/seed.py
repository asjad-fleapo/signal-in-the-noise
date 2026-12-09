"""Helpers for portfolio tests: a seeded run in the temp DB and synthetic daily closes.

Forecast rows are inserted directly (not through calibration) so each test controls p_yes exactly.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, timedelta

from app.data import universe
from app.data.prices import Close
from app.data.universe import IST, is_trading_day
from app.portfolio.book import BENCHMARK
from app.store.db import session

BASE = date(2026, 12, 9)  # a Wednesday: the first run date
COMMITTED = datetime(2026, 12, 9, 15, 45, tzinfo=IST)
PRICE = 100.0
NIFTY = 25_000.0
P_YES = {"INFY": 70, "RELIANCE": 62, "HDFCBANK": 62, "ICICIBANK": 59, "ITC": 58, "TCS": 54, "SBIN": 51}


def seed_run(
    p_by_ticker: Mapping[str, int] = P_YES,
    *,
    committed: datetime = COMMITTED,
    base: date = BASE,
    price: float = PRICE,
    nifty: float | None = NIFTY,
) -> int:
    """Insert a done full run and version-1 forecasts for `p_by_ticker`; returns the run id."""
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO runs(kind, status, started_at) VALUES ('full', 'done', ?)", (committed.isoformat(),)
        )
        run_id = int(cur.lastrowid or 0)
        for ticker, p in p_by_ticker.items():
            stock = universe.get(ticker)
            conn.execute(
                """INSERT INTO forecast_versions (forecast_id, version, run_id, ticker, name, sector, question,
                       p_yes, p_raw, band_lo, band_hi, committed_at, base_date, base_close, nifty_base_close,
                       resolves_on)
                   VALUES (?, 1, ?, ?, ?, ?, 'Beats NIFTY 50 by 6 Jan 2027?', ?, ?, ?, ?, ?, ?, ?, ?, '2027-01-06')""",
                (
                    universe.forecast_id(run_id, ticker), run_id, ticker, stock.name, stock.sector, p, p,
                    max(1, p - 5), min(99, p + 5), committed.isoformat(), base.isoformat(), price, nifty,
                ),
            )  # fmt: skip
    return run_id


def trading_days(start: date, n: int) -> list[date]:
    """`n` trading days from `start` (inclusive when it is one)."""
    out: list[date] = []
    d = start
    while len(out) < n:
        if is_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def closes(
    tickers: Iterable[str],
    days: Iterable[date],
    price: Callable[[str, date], float] = lambda _t, _d: PRICE,
    nifty: Callable[[date], float] = lambda _d: NIFTY,
) -> dict[str, list[Close]]:
    """Synthetic closes: `price(ticker, day)` for each stock and `nifty(day)` under the benchmark key."""
    days = list(days)
    out: dict[str, list[Close]] = {t: [{"date": d.isoformat(), "close": price(t, d)} for d in days] for t in tickers}
    out[BENCHMARK] = [{"date": d.isoformat(), "close": nifty(d)} for d in days]
    return out
