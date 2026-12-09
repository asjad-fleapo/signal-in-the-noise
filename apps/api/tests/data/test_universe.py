"""app/data/universe.py: the NSE calendar (trading days, market hours, last close)."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from app.data.universe import IST, MARKET_CLOSE, NSE_HOLIDAYS, is_market_open, is_trading_day, last_close, now_ist


def _ist(y: int, m: int, d: int, hh: int, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=IST)


def test_now_ist_is_in_ist() -> None:
    assert now_ist().utcoffset() == IST.utcoffset(None)


def test_trading_day_rules() -> None:
    assert is_trading_day(date(2026, 12, 9))  # Wednesday
    assert not is_trading_day(date(2026, 12, 12))  # Saturday
    assert not is_trading_day(date(2026, 12, 25))  # Christmas holiday
    assert date(2026, 12, 25) in NSE_HOLIDAYS


@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (_ist(2026, 12, 9, 9, 14), False),
        (_ist(2026, 12, 9, 9, 15), True),
        (_ist(2026, 12, 9, 15, 29), True),
        (_ist(2026, 12, 9, 15, 30), False),
        (_ist(2026, 12, 12, 11), False),  # Saturday
        (_ist(2026, 12, 25, 11), False),  # holiday
    ],
)
def test_is_market_open(at: datetime, expected: bool) -> None:
    assert is_market_open(at) is expected


def test_is_market_open_converts_other_zones() -> None:
    utc_morning = datetime.fromisoformat("2026-12-09T05:00:00+00:00")  # 10:30 IST
    assert is_market_open(utc_morning) is True


@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (_ist(2026, 12, 9, 16), _ist(2026, 12, 9, 15, 30)),  # after today's close
        (_ist(2026, 12, 9, 10), _ist(2026, 12, 8, 15, 30)),  # before it: yesterday
        (_ist(2026, 12, 14, 8), _ist(2026, 12, 11, 15, 30)),  # Monday morning: Friday
        (_ist(2026, 12, 28, 8), _ist(2026, 12, 24, 15, 30)),  # skips weekend and Christmas
    ],
)
def test_last_close(at: datetime, expected: datetime) -> None:
    assert last_close(at) == expected


def test_last_close_defaults_to_now() -> None:
    close = last_close()
    assert close <= now_ist()
    assert close.time() == MARKET_CLOSE
    assert is_trading_day(close.date())


def test_holidays_are_all_weekdays() -> None:
    """A weekend in the holiday list would be a typo for some other date."""
    assert all(d.weekday() < 5 for d in NSE_HOLIDAYS)
