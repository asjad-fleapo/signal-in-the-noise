"""scripts/resolve.py: scoring due forecasts against ^NSEI on synthetic price series (no network)."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd
import pytest
import yfinance

from app.data.universe import IST
from app.forecast.calibrate import Shrink
from app.store import ledger
from app.store.db import session
from app.store.ledger import NewForecast
from scripts import resolve as job

BASE, END = date(2026, 12, 9), date(2027, 1, 6)
COMMIT = datetime(2026, 12, 9, 15, 30, tzinfo=IST)
HDFC = NewForecast(0, "HDFCBANK", "HDFC Bank", "Banks", 69, 76, 62, 6, 1700.0, 24000.0)
TCS = replace(HDFC, index=1, ticker="TCS", name="TCS", sector="IT", base_close=4000.0)
NIFTY_UP_2PCT: job.Closes = {BASE: 24000.0, date(2026, 12, 10): 24100.0, END: 24480.0}


class FakePrices:
    """Fetch stand-in: canned series per symbol, records every call, can fail for chosen symbols."""

    def __init__(self, series: dict[str, job.Closes], fail: frozenset[str] = frozenset()) -> None:
        self.series, self.fail = series, fail
        self.calls: list[tuple[str, date, date]] = []

    def __call__(self, symbol: str, start: date, end: date) -> job.Closes:
        self.calls.append((symbol, start, end))
        if symbol in self.fail:
            raise ConnectionError(f"{symbol} unavailable")
        return self.series.get(symbol, {})


def _publish(*rows: NewForecast) -> list[str]:
    with session() as conn:
        cur = conn.execute("INSERT INTO runs(kind, status, started_at) VALUES ('full', 'done', '2026-12-09T09:00')")
        assert cur.lastrowid is not None
        return ledger.insert_v1_batch(conn, cur.lastrowid, list(rows), k=Shrink(), committed_at=COMMIT)


def _resolutions() -> dict[str, tuple[int, float, float]]:
    with session() as conn:
        rows = conn.execute("SELECT forecast_id, outcome, stock_return, nifty_return FROM resolutions").fetchall()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def _run(fetch: FakePrices, on: date = END) -> job.Report:
    with session() as conn:
        return job.resolve(conn, on, fetch)


@pytest.mark.parametrize(
    ("stock", "nifty", "expected"),
    [(0.03, 0.02, 1), (0.02, 0.02, 0), (-0.01, 0.02, 0), (-0.01, -0.02, 1)],
)
def test_outcome_is_strict(stock: float, nifty: float, expected: int) -> None:
    assert job.outcome(stock, nifty) == expected


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2027, 1, 6, 15, 59, tzinfo=IST), date(2027, 1, 5)),
        (datetime(2027, 1, 6, 16, 0, tzinfo=IST), date(2027, 1, 6)),
        (datetime(2027, 1, 6, 10, 31, tzinfo=UTC), date(2027, 1, 6)),  # 16:01 IST
    ],
)
def test_scoring_date_waits_for_the_close_to_settle(now: datetime, expected: date) -> None:
    assert job.scoring_date(now) == expected


def test_window_return() -> None:
    series = {BASE: 100.0, END: 110.0}
    assert job.window_return(series, BASE, END, 999.0) == pytest.approx(0.10)
    assert job.window_return({END: 110.0}, BASE, END, 100.0) == pytest.approx(0.10)  # stored base as fallback
    assert job.window_return({BASE: 100.0}, BASE, END, 100.0) is None


def test_resolve_scores_beat_and_miss_with_one_fetch_per_symbol() -> None:
    hdfc, tcs = _publish(HDFC, TCS)
    fetch = FakePrices(
        {
            "^NSEI": NIFTY_UP_2PCT,
            "HDFCBANK.NS": {BASE: 1700.0, END: 1785.0},  # +5% beats +2%
            "TCS.NS": {BASE: 4000.0, END: 4040.0},  # +1% lags
        }
    )
    report = _run(fetch)
    assert (report.resolved, report.skipped) == ([hdfc, tcs], [])
    got = _resolutions()
    assert got[hdfc] == pytest.approx((1, 0.05, 0.02))
    assert got[tcs] == pytest.approx((0, 0.01, 0.02))
    assert sorted(c[0] for c in fetch.calls) == ["HDFCBANK.NS", "TCS.NS", "^NSEI"]
    assert {(c[1], c[2]) for c in fetch.calls} == {(BASE, END)}


def test_a_tie_is_a_no() -> None:
    (fid,) = _publish(HDFC)
    _run(FakePrices({"^NSEI": NIFTY_UP_2PCT, "HDFCBANK.NS": {BASE: 1000.0, END: 1020.0}}))
    assert _resolutions()[fid][0] == 0


def test_both_ends_come_from_the_same_adjusted_series() -> None:
    # After a dividend, the adjusted series rescales the base bar: the total return is 1785 / 1683 − 1.
    (fid,) = _publish(HDFC)
    _run(FakePrices({"^NSEI": NIFTY_UP_2PCT, "HDFCBANK.NS": {BASE: 1683.0, END: 1785.0}}))
    assert _resolutions()[fid][1] == pytest.approx(1785 / 1683 - 1, abs=1e-6)


def test_missing_resolution_bar_skips_then_resolves_later() -> None:
    (fid,) = _publish(HDFC)
    early = FakePrices({"^NSEI": {BASE: 24000.0}, "HDFCBANK.NS": {BASE: 1700.0, END: 1785.0}})
    assert _run(early).skipped == [fid]
    assert _resolutions() == {}
    later = FakePrices({"^NSEI": NIFTY_UP_2PCT, "HDFCBANK.NS": {BASE: 1700.0, END: 1785.0}})
    assert _run(later).resolved == [fid]
    assert _run(later).resolved == []  # already resolved: nothing left to do


def test_a_failed_fetch_skips_that_stock_only(caplog: pytest.LogCaptureFixture) -> None:
    hdfc, tcs = _publish(HDFC, TCS)
    fetch = FakePrices({"^NSEI": NIFTY_UP_2PCT, "TCS.NS": {BASE: 4000.0, END: 4200.0}}, fail=frozenset({"HDFCBANK.NS"}))
    with caplog.at_level(logging.WARNING):
        report = _run(fetch)
    assert (report.resolved, report.skipped) == ([tcs], [hdfc])
    assert "HDFCBANK.NS" in caplog.text


def test_nothing_due_fetches_nothing() -> None:
    _publish(HDFC)
    fetch = FakePrices({})
    assert _run(fetch, on=date(2027, 1, 5)) == job.Report()
    assert fetch.calls == []


def test_fetch_closes_reads_adjusted_daily_bars(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeTicker:
        def __init__(self, symbol: str) -> None:
            seen["symbol"] = symbol

        def history(self, **kwargs: Any) -> pd.DataFrame:
            seen.update(kwargs)
            index = pd.DatetimeIndex(["2026-12-09", "2027-01-06"]).tz_localize("Asia/Kolkata")
            return pd.DataFrame({"Close": [1700.25, 1785.5]}, index=index)

    monkeypatch.setattr(yfinance, "Ticker", FakeTicker)
    assert job.fetch_closes("HDFCBANK.NS", BASE, END) == {BASE: 1700.25, END: 1785.5}
    assert seen == {
        "symbol": "HDFCBANK.NS",
        "start": "2026-12-09",
        "end": "2027-01-07",  # yfinance's end is exclusive
        "interval": "1d",
        "auto_adjust": True,
    }


def test_main_commits_what_it_resolves() -> None:
    (fid,) = _publish(HDFC)
    prices = FakePrices({"^NSEI": NIFTY_UP_2PCT, "HDFCBANK.NS": {BASE: 1700.0, END: 1785.0}})
    report = job.main(datetime(2027, 1, 6, 16, 30, tzinfo=IST), prices)
    assert report.resolved == [fid]
    assert fid in _resolutions()


def test_main_defaults_to_now_and_survives_a_dead_feed(monkeypatch: pytest.MonkeyPatch) -> None:
    _publish(HDFC)
    monkeypatch.setattr(job, "now_ist", lambda: datetime(2027, 1, 7, 9, 0, tzinfo=IST))
    report = job.main()  # the conftest blocks yfinance, so every fetch fails and is skipped
    assert (len(report.resolved), len(report.skipped)) == (0, 1)
