"""app/services/portfolio.py on a seeded temp DB with prices monkeypatched: empty book, opening book,
paper trades (queued, refused, stale), the closes loader and the post-run rebuild."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime

import pytest

from app.core.errors import ApiError
from app.data import universe
from app.data.universe import IST
from app.portfolio import book
from app.services import portfolio as svc
from app.store.db import session
from tests.portfolio.seed import BASE, P_YES, closes, seed_run, trading_days

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)  # Thursday, market open: a trade now fills at today's close
DAYS = trading_days(BASE, 2)


@pytest.fixture(autouse=True)
def prices(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Synthetic closes for 9 and 10 Dec, and a fixed clock."""
    svc.reset_cache()
    monkeypatch.setattr(svc, "load_closes", lambda tickers: closes([*P_YES, *tickers], DAYS))
    monkeypatch.setattr(universe, "now_ist", lambda: NOW)
    yield
    svc.reset_cache()


def count(table: str) -> int:
    with session() as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608 (fixed names)


def test_before_the_first_run_the_book_is_empty_not_an_error() -> None:
    p = svc.get_portfolio()
    assert (p.started_on, p.day, p.value, p.start_value, p.cash_pct) == ("", 0, 1_000_000, 1_000_000, 100.0)
    assert (p.sharpe, p.sharpe_ready_in_days, p.drawdown_pct, p.holdings, p.trades) == (None, 20, 0.0, [], [])
    assert [m.state for m in p.limits] == ["ok", "ok", "ok"]


def test_after_a_run_the_opening_book_adds_up_to_one_hundred() -> None:
    seed_run()
    p = svc.get_portfolio()
    assert p.started_on == BASE.isoformat()
    assert p.day == 2  # 9 Dec opening row + the 10 Dec close
    assert sum(h.weight_pct for h in p.holdings) + p.cash_pct == pytest.approx(100.0, abs=0.1)
    assert {h.ticker: h.p_yes for h in p.holdings}["INFY"] == 70
    assert p.holdings[0].ticker == "INFY"
    assert p.sharpe is None
    assert p.sharpe_ready_in_days == 19
    assert len(p.trades) == 6
    assert svc.get_portfolio().day == 2  # catch_up is idempotent


def test_a_paper_trade_is_queued_and_the_meters_use_post_trade_weights() -> None:
    run_id = seed_run()
    p, trade = svc.paper_trade("TCS", 8.0, universe.forecast_id(run_id, "TCS"))
    assert (trade.ticker, trade.side, trade.from_pct, trade.to_pct) == ("TCS", "add", 3.0, 8.0)
    assert trade.reason == "Your practice change. Fills at the close on 10 Dec."
    position = p.limits[0]
    assert position.current == 9.0  # INFY at 9 is still the largest, TCS queued at 8
    with session() as conn:
        assert [q.ticker for q in book.queued(conn)] == ["TCS"]


def test_a_trade_over_a_limit_is_refused_logged_and_writes_nothing() -> None:
    run_id = seed_run()
    svc.get_portfolio()
    before = count("trades")
    with pytest.raises(svc.LimitRefusedError) as caught:
        svc.paper_trade("TCS", 12.0, universe.forecast_id(run_id, "TCS"))
    assert (caught.value.status, caught.value.code, caught.value.max_allowed_pct) == (422, "limit_position", 10.0)
    assert count("trades") == before
    with session() as conn:
        kind, where, text = conn.execute("SELECT kind, where_, text FROM guardrail_events").fetchone()
    assert (kind, where) == ("limit_refused", "portfolio.paper_trade")
    assert json.loads(text) == {"ticker": "TCS", "requested": 12.0, "max_allowed": 10.0, "limit": "limit_position"}


def test_a_sector_refusal_names_the_sector() -> None:
    run_id = seed_run({**P_YES, "AXISBANK": 54})
    svc.paper_trade("HDFCBANK", 10.0, universe.forecast_id(run_id, "HDFCBANK"))
    svc.paper_trade("ICICIBANK", 10.0, universe.forecast_id(run_id, "ICICIBANK"))
    with pytest.raises(svc.LimitRefusedError) as caught:
        svc.paper_trade("SBIN", 9.0, universe.forecast_id(run_id, "SBIN"))
    assert (caught.value.code, caught.value.max_allowed_pct) == ("limit_sector", 7.0)
    assert caught.value.detail == (
        "Banking is at 23% of the 30% limit, so the most we can add to State Bank of India is 7% (up to 7%)."
    )


def test_adds_are_refused_while_the_drawdown_stop_is_on() -> None:
    run_id = seed_run()
    svc.get_portfolio()
    with session() as conn:
        book._set_drawdown(conn, book.DrawdownState(active=True, since=BASE.isoformat()))
    with pytest.raises(svc.LimitRefusedError) as caught:
        svc.paper_trade("TCS", 4.0, universe.forecast_id(run_id, "TCS"))
    assert caught.value.code == "drawdown_stop"
    _, trim = svc.paper_trade("TCS", 1.0, universe.forecast_id(run_id, "TCS"))
    assert trim.side == "trim"


def test_no_run_and_stale_forecasts_are_refused() -> None:
    with pytest.raises(ApiError) as no_run:
        svc.paper_trade("TCS", 3.0, "F-0001")
    assert (no_run.value.status, no_run.value.code) == (404, "no_run_yet")
    first = seed_run()
    seed_run()
    with pytest.raises(ApiError) as stale:
        svc.paper_trade("TCS", 3.0, universe.forecast_id(first, "TCS"))
    assert (stale.value.status, stale.value.code) == (409, "stale_forecast")


def test_rebuild_after_run_queues_the_rebalance() -> None:
    seed_run()
    svc.get_portfolio()
    run2 = seed_run({**P_YES, "INFY": 54})
    plans = svc.rebuild_after_run(run2, now=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    assert [(p.ticker, p.to_pct) for p in plans] == [("INFY", 3.0)]
    assert svc.rebuild_after_run(run2) == []  # already queued: nothing more to do


def test_load_closes_uses_live_prices_then_the_snapshot_and_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    svc.reset_cache()
    calls: list[list[str]] = []

    def live(symbols: list[str], period: str) -> dict[str, list[dict[str, object]]]:
        calls.append(symbols)
        return {"TCS.NS": [{"date": "2026-12-10", "close": 3300.0}]}

    monkeypatch.setattr(svc, "download_history", live)
    got = svc.load_closes(["TCS", "HDFCBANK"])
    assert got["TCS"] == [{"date": "2026-12-10", "close": 3300.0}]
    assert got["HDFCBANK"][-1]["date"] == "2026-12-09"  # from the bundled snapshot of real closes
    assert got[book.BENCHMARK]
    assert svc.load_closes(["TCS"])["TCS"][0]["close"] == 3300.0
    assert len(calls) == 1  # the second call came from the cache


def test_load_closes_falls_back_to_the_snapshot_when_the_fetch_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    svc.reset_cache()

    def down(symbols: list[str], period: str) -> dict[str, list[dict[str, object]]]:
        raise RuntimeError("no network")

    monkeypatch.setattr(svc, "download_history", down)
    assert svc.load_closes(["INFY"])["INFY"][-1]["date"] == "2026-12-09"


def test_adding_a_stock_the_rebalance_already_queued_is_recorded_as_an_add_from_zero() -> None:
    """Regression for the live record {"ticker":"ITC","side":"trim","from_pct":3.8,"to_pct":3.8}."""
    seed_run()
    svc.get_portfolio()
    run2 = seed_run({**P_YES, "SBIN": 58})  # SBIN (not held) now sizes to 4.5%
    svc.rebuild_after_run(run2, now=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    p, trade = svc.paper_trade("SBIN", 4.5, universe.forecast_id(run2, "SBIN"))
    assert (trade.ticker, trade.side, trade.from_pct, trade.to_pct) == ("SBIN", "add", 0.0, 4.5)
    sbin = [q for q in p.queued if q.ticker == "SBIN"]
    assert [(q.side, q.from_pct, q.to_pct, q.fill_date) for q in sbin] == [("add", 0.0, 4.5, "2026-12-10")]
    assert p.queued[0].ticker == "SBIN"  # newest first


def test_the_book_lists_every_queued_trade_with_its_fill_date() -> None:
    run_id = seed_run()
    assert svc.get_portfolio().queued == []
    svc.paper_trade("TCS", 1.0, universe.forecast_id(run_id, "TCS"))
    p, _ = svc.paper_trade("SBIN", 3.0, universe.forecast_id(run_id, "SBIN"))
    assert [(q.ticker, q.name, q.side, q.from_pct, q.to_pct) for q in p.queued] == [
        ("SBIN", "State Bank of India", "add", 0.0, 3.0),
        ("TCS", "Tata Consultancy Services", "trim", 3.0, 1.0),
    ]
    assert {q.fill_date for q in p.queued} == {"2026-12-10"}
