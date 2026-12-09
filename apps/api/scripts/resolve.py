"""Resolve forecasts whose date has come: did the stock's total return beat the NIFTY 50? (spec §4).

Run from apps/api: `../../scripts/py -m scripts.resolve`.

For every open forecast with `resolves_on` on or before the scoring date:
    stock_return = adj_close(resolves_on) / adj_close(base_date) − 1     yfinance {T}.NS, auto_adjust
    nifty_return = close(resolves_on) / close(base_date) − 1             ^NSEI
    outcome      = 1 if stock_return > nifty_return else 0               strict: a tie is a "no"
Both ends of each return come from the same fetched series (so dividends inside the window
count); the base close stored at commit time is used only if that series lacks the base bar.
A forecast is skipped, to be tried again later, when the resolution-day bar is not out yet.
Resolutions are final: the database refuses to change them.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Literal

import yfinance as yf

from app.data.universe import IST, now_ist
from app.store.db import init_db, session
from app.store.ledger import Due, due_for_resolution, insert_resolution

log = logging.getLogger("scripts.resolve")

NIFTY = "^NSEI"
SCORE_AFTER = time(16, 0)  # IST: the day's closing bar is settled by then

Closes = dict[date, float]
Fetch = Callable[[str, date, date], Closes]


@dataclass
class Report:
    """Which forecasts were resolved and which were left for a later run."""

    resolved: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def fetch_closes(symbol: str, start: date, end: date) -> Closes:
    """Daily (dividend- and split-adjusted) closes for `symbol` from `start` to `end` inclusive."""
    history = yf.Ticker(symbol).history(
        start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(), interval="1d", auto_adjust=True
    )
    return {idx.date(): float(row["Close"]) for idx, row in history.iterrows()}


def scoring_date(now: datetime) -> date:
    """The latest day whose close counts: today from 16:00 IST, else yesterday."""
    at = now.astimezone(IST)
    return at.date() if at.time() >= SCORE_AFTER else at.date() - timedelta(days=1)


def outcome(stock_return: float, nifty_return: float) -> Literal[0, 1]:
    """1 if the stock beat the index (strictly), else 0."""
    return 1 if stock_return > nifty_return else 0


def window_return(series: Closes, start: date, end: date, stored_start: float) -> float | None:
    """end/start − 1 from one series (stored start if that bar is missing); None without the end bar."""
    if end not in series:
        return None
    base = series.get(start, stored_start)
    return series[end] / base - 1


def _safe_fetch(fetch: Fetch, symbol: str, start: date, end: date) -> Closes:
    try:
        return fetch(symbol, start, end)
    except Exception:
        log.warning("price fetch failed for %s; will retry on the next run", symbol, exc_info=True)
        return {}


def _resolve_one(conn: sqlite3.Connection, due: Due, stock: Closes, nifty: Closes) -> bool:
    stock_ret = window_return(stock, due.base_date, due.resolves_on, due.base_close)
    nifty_ret = window_return(nifty, due.base_date, due.resolves_on, due.nifty_base_close)
    if stock_ret is None or nifty_ret is None:
        return False
    insert_resolution(
        conn,
        due.forecast_id,
        outcome=outcome(stock_ret, nifty_ret),
        stock_return=round(stock_ret, 6),
        nifty_return=round(nifty_ret, 6),
    )
    return True


def resolve(conn: sqlite3.Connection, on: date, fetch: Fetch = fetch_closes) -> Report:
    """Resolve every open forecast due on or before `on`; fetch each ticker and ^NSEI once."""
    report = Report()
    due = due_for_resolution(conn, on)
    if not due:
        return report
    start, end = min(d.base_date for d in due), max(d.resolves_on for d in due)
    nifty = _safe_fetch(fetch, NIFTY, start, end)
    series: dict[str, Closes] = {}
    for d in due:
        if d.ticker not in series:
            series[d.ticker] = _safe_fetch(fetch, f"{d.ticker}.NS", start, end)
        done = _resolve_one(conn, d, series[d.ticker], nifty)
        (report.resolved if done else report.skipped).append(d.forecast_id)
    return report


def main(now: datetime | None = None, fetch: Fetch = fetch_closes) -> Report:
    """Resolve what is due as of `now` (default: the current IST time), commit, and log the counts."""
    on = scoring_date(now or now_ist())
    init_db()  # a fresh database has nothing due, but must not crash
    with session() as conn:
        report = resolve(conn, on, fetch)
    log.info("resolved %d, skipped %d (scoring date %s)", len(report.resolved), len(report.skipped), on)
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
