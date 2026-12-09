"""Market calendar for NSE. Phase 1 adds the fixed 40-stock universe here.

Holiday list is hard-coded (spec 20 allows it). Verify against the NSE
holiday circular before relying on it for resolution dates.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

NSE_HOLIDAYS: set[date] = {
    date(2026, 1, 26), date(2026, 3, 3), date(2026, 3, 26), date(2026, 3, 31),
    date(2026, 4, 3), date(2026, 4, 14), date(2026, 5, 1), date(2026, 5, 28),
    date(2026, 6, 26), date(2026, 9, 14), date(2026, 10, 2), date(2026, 10, 20),
    date(2026, 11, 10), date(2026, 11, 24), date(2026, 12, 25),
    date(2027, 1, 26),
}


def now_ist() -> datetime:
    return datetime.now(IST)


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in NSE_HOLIDAYS


def is_market_open(at: datetime | None = None) -> bool:
    at = (at or now_ist()).astimezone(IST)
    return is_trading_day(at.date()) and MARKET_OPEN <= at.time() < MARKET_CLOSE


def last_close(at: datetime | None = None) -> datetime:
    """The most recent 15:30 IST close at or before `at`."""
    at = (at or now_ist()).astimezone(IST)
    d = at.date()
    if not (is_trading_day(d) and at.time() >= MARKET_CLOSE):
        d -= timedelta(days=1)
        while not is_trading_day(d):
            d -= timedelta(days=1)
    return datetime.combine(d, MARKET_CLOSE, tzinfo=IST)
