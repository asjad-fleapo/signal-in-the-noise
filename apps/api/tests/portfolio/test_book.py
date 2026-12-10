"""app/portfolio/book.py: fill timing and maths, the opening book, catch_up, queued fills and the drawdown stop."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import date, datetime

import pytest

from app.data.prices import Close
from app.data.universe import IST
from app.portfolio import book
from app.portfolio.sizing import PlannedTrade
from app.store.db import connect
from tests.portfolio.seed import BASE, COMMITTED, NIFTY, P_YES, PRICE, closes, seed_run, trading_days

TICKERS = list(P_YES)
DAYS = trading_days(BASE, 12)  # 9 Dec onward


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = connect()
    yield c
    c.close()


def opened(conn: sqlite3.Connection) -> int:
    run_id = seed_run()
    book.rebuild_book(conn, run_id, {}, now=COMMITTED)
    return run_id


def trades(conn: sqlite3.Connection) -> list[tuple[str, str, float, float, str]]:
    rows = conn.execute("SELECT ticker, side, qty, price, status FROM trades ORDER BY id").fetchall()
    return [tuple(r) for r in rows]


# ---- pure ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("at", "fills_on"),
    [
        (datetime(2026, 12, 10, 11, 0, tzinfo=IST), date(2026, 12, 10)),  # Thursday, market open
        (datetime(2026, 12, 10, 15, 30, tzinfo=IST), date(2026, 12, 11)),  # at the close: next day
        (datetime(2026, 12, 11, 20, 0, tzinfo=IST), date(2026, 12, 14)),  # Friday night: Monday
        (datetime(2026, 12, 24, 16, 0, tzinfo=IST), date(2026, 12, 28)),  # 25 Dec holiday, then weekend
        (datetime(2026, 12, 12, 10, 0, tzinfo=IST), date(2026, 12, 14)),  # Saturday
    ],
)
def test_fill_date(at: datetime, fills_on: date) -> None:
    assert book.fill_date_for(at) == fills_on


def test_fill_maths() -> None:
    assert book.fill_qty(6.0, 1_000_000, 100.0, 0) == 600
    assert book.fill_qty(3.0, 1_000_000, 100.0, 600) == -300
    assert book.fill_qty(6.0, 1_000_000, 333.0, 0) == 180  # whole shares only
    assert book.trade_cost(-300, 100.0) == pytest.approx(30.0)
    assert book.new_avg_price(100, 50.0, 100, 70.0) == 60.0
    series = [{"date": "2026-12-09", "close": 1.0}, {"date": "2026-12-11", "close": 2.0}]
    assert book.close_on(series, date(2026, 12, 11)) == 2.0  # type: ignore[arg-type]
    assert book.close_on(series, date(2026, 12, 10)) is None  # type: ignore[arg-type]
    assert book.close_at_or_before(series, date(2026, 12, 10)) == 1.0  # type: ignore[arg-type]
    assert book.close_at_or_before(series, date(2026, 12, 8)) is None  # type: ignore[arg-type]


# ---- opening book ----------------------------------------------------------------------------


def test_before_the_first_run_there_is_no_book(conn: sqlite3.Connection) -> None:
    assert book.started_on(conn) is None
    assert book.cash(conn) == book.START_VALUE
    assert book.catch_up(conn, closes(TICKERS, DAYS), today=DAYS[-1]) == 0
    assert book.equity(conn) == []
    assert book.drawdown_state(conn) == book.DrawdownState(active=False)


def test_opening_book_fills_at_the_runs_own_close_with_cost(conn: sqlite3.Connection) -> None:
    run_id = seed_run()
    plans = book.rebuild_book(conn, run_id, {}, now=COMMITTED)
    assert [(p.ticker, p.to_pct) for p in plans] == [
        ("INFY", 9.0),
        ("HDFCBANK", 6.0),
        ("RELIANCE", 6.0),
        ("ICICIBANK", 4.9),
        ("ITC", 4.5),
        ("TCS", 3.0),
    ]  # fmt: skip  (SBIN at 51 is not held)
    held = book.positions(conn)
    assert held["INFY"] == (900.0, PRICE)
    assert "SBIN" not in held
    invested = sum(q * PRICE for q, _ in held.values())
    assert invested == 334_000
    assert book.cash(conn) == pytest.approx(book.START_VALUE - invested * 1.001)
    assert all(status == "filled" and price == PRICE for *_, price, status in trades(conn))
    assert book.started_on(conn) == BASE
    [first] = book.equity(conn)
    assert (first.date, first.nifty) == ("2026-12-09", book.START_VALUE)
    assert first.value == pytest.approx(book.START_VALUE - invested * 0.001)


def test_opening_book_skips_a_stock_without_a_close(conn: sqlite3.Connection) -> None:
    run_id = seed_run({"INFY": 70, "TCS": 54}, price=0.0)
    assert book.rebuild_book(conn, run_id, {}, now=COMMITTED) == []
    assert book.positions(conn) == {}
    assert book.started_on(conn) == BASE


def test_a_weight_too_small_for_one_share_buys_nothing(conn: sqlite3.Connection) -> None:
    run_id = seed_run({"INFY": 70}, price=1e8)
    assert [p.ticker for p in book.rebuild_book(conn, run_id, {}, now=COMMITTED)] == ["INFY"]
    assert book.positions(conn) == {}
    assert trades(conn) == [("INFY", "add", 0.0, 1e8, "filled")]


def test_a_run_without_base_prices_does_not_start_the_book(conn: sqlite3.Connection) -> None:
    run_id = seed_run(nifty=None)
    assert book.rebuild_book(conn, run_id, {}, now=COMMITTED) == []
    assert book.run_base(conn, 999) is None
    assert book.started_on(conn) is None


# ---- catch_up --------------------------------------------------------------------------------


def test_catch_up_appends_one_row_per_trading_day_and_is_idempotent(conn: sqlite3.Connection) -> None:
    opened(conn)
    prices = closes(TICKERS, DAYS[:4], price=lambda _t, d: PRICE * (1 + 0.01 * DAYS.index(d)),
                    nifty=lambda d: NIFTY * (1 + 0.02 * DAYS.index(d)))  # fmt: skip
    assert book.catch_up(conn, prices, today=DAYS[3]) == 3
    series = book.equity(conn)
    assert [p.date for p in series] == [d.isoformat() for d in DAYS[:4]]
    assert series[-1].nifty == pytest.approx(book.START_VALUE * 1.06)
    held = sum(q for q, _ in book.positions(conn).values())
    assert series[-1].value == pytest.approx(book.cash(conn) + held * PRICE * 1.03)
    assert book.catch_up(conn, prices, today=DAYS[3]) == 0
    assert len(book.equity(conn)) == 4


def test_catch_up_stops_at_today_and_without_prices(conn: sqlite3.Connection) -> None:
    opened(conn)
    assert book.catch_up(conn, closes(TICKERS, DAYS[:5]), today=DAYS[2]) == 2
    assert book.catch_up(conn, {}, today=DAYS[-1]) == 0
    assert len(book.equity(conn)) == 3


def test_a_holding_without_a_close_is_marked_at_its_average_price(conn: sqlite3.Connection) -> None:
    opened(conn)
    prices = closes(["INFY"], DAYS[1:3], price=lambda _t, _d: 200.0)
    book.catch_up(conn, prices, today=DAYS[2])
    weights = book.filled_weights(conn, prices, DAYS[2])
    assert weights["INFY"] > weights["HDFCBANK"] * 2  # INFY doubled; the rest stay at cost


# ---- queued trades ---------------------------------------------------------------------------


def test_a_queued_add_fills_at_the_close_of_its_fill_date_with_cost(conn: sqlite3.Connection) -> None:
    opened(conn)
    cash_before = book.cash(conn)
    at = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 5.0, "Your practice change."), at=at, forecast_id="F-0001")
    assert [q.ticker for q in book.queued(conn)] == ["TCS"]
    prices = closes(TICKERS, DAYS[:3], price=lambda t, d: 120.0 if (t, d) == ("TCS", DAYS[1]) else PRICE)
    book.catch_up(conn, prices, today=DAYS[2])
    assert book.queued(conn) == []
    ticker, side, qty, price, status = trades(conn)[-1]
    assert (ticker, side, price, status) == ("TCS", "add", 120.0, "filled")
    assert book.cash(conn) == pytest.approx(cash_before - qty * 120.0 * 1.001)
    tcs_qty, avg = book.positions(conn)["TCS"]
    assert tcs_qty == 300 + qty
    assert avg == pytest.approx((300 * PRICE + qty * 120.0) / tcs_qty)


def test_a_trade_after_the_close_waits_for_the_next_close(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 0.0, "r"), at=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    book.catch_up(conn, closes(TICKERS, DAYS[:2]), today=DAYS[1])
    assert [q.ticker for q in book.queued(conn)] == ["TCS"]
    book.catch_up(conn, closes(TICKERS, DAYS[:3]), today=DAYS[2])
    assert book.queued(conn) == []
    assert "TCS" not in book.positions(conn)  # trimmed to zero: the position is gone


def test_a_trade_waits_when_its_stock_has_no_close_that_day(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 5.0, "r"), at=datetime(2026, 12, 10, 11, 0, tzinfo=IST))
    prices = closes([t for t in TICKERS if t != "TCS"], DAYS[:2])
    book.catch_up(conn, prices, today=DAYS[1])
    assert [q.ticker for q in book.queued(conn)] == ["TCS"]


def test_a_newer_queued_trade_replaces_the_older_one(conn: sqlite3.Connection) -> None:
    opened(conn)
    at = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 5.0, "r"), at=at)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 4.0, "r"), at=at)
    assert [q.to_pct for q in book.queued(conn)] == [4.0]
    weights, cash = book.effective_weights(conn, {"TCS": 3.0, "INFY": 9.0})
    assert (weights, cash) == ({"TCS": 4.0, "INFY": 9.0}, 87.0)


def stored(conn: sqlite3.Connection, ticker: str) -> tuple[str, float, float]:
    """(side, from_pct, to_pct) of the stock's queued trade."""
    q = next(q for q in book.queued(conn) if q.ticker == ticker)
    return q.side, q.from_pct, q.to_pct


def weight_after_fill(conn: sqlite3.Connection, ticker: str) -> float:
    prices = closes([*TICKERS, ticker], DAYS[:2])
    book.catch_up(conn, prices, today=DAYS[1])
    assert book.queued(conn) == []
    return book.filled_weights(conn, prices, DAYS[1]).get(ticker, 0.0)


AT = datetime(2026, 12, 10, 11, 0, tzinfo=IST)  # fills at the 10 Dec close (DAYS[1])


def test_adding_a_stock_not_held_is_an_add_from_zero(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("SBIN", 0.0, 3.8, "Your practice change."), at=AT)
    assert stored(conn, "SBIN") == ("add", 0.0, 3.8)
    assert weight_after_fill(conn, "SBIN") == pytest.approx(3.8, abs=0.1)


def test_adding_to_a_stock_with_a_queued_add_starts_from_zero_not_the_queued_target(
    conn: sqlite3.Connection,
) -> None:
    """Regression: the caller passes the post-trade weight (3.8, the queued target) as the start; the
    stored trade was a 3.8 → 3.8 trim that replaced the queued add and bought nothing."""
    opened(conn)
    book.queue_trade(conn, PlannedTrade("SBIN", 0.0, 3.8, "Full-run rebalance."), at=AT)
    book.queue_trade(conn, PlannedTrade("SBIN", 3.8, 3.8, "Your practice change."), at=AT)
    assert stored(conn, "SBIN") == ("add", 0.0, 3.8)
    assert len(book.queued(conn)) == 1
    assert weight_after_fill(conn, "SBIN") == pytest.approx(3.8, abs=0.1)


def test_a_lower_target_on_a_queued_add_is_still_an_add_from_the_filled_weight(conn: sqlite3.Connection) -> None:
    opened(conn)  # TCS is held at 3%
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 6.0, "r"), at=AT)
    book.queue_trade(conn, PlannedTrade("TCS", 6.0, 4.0, "r"), at=AT)
    assert stored(conn, "TCS") == ("add", 3.0, 4.0)
    assert weight_after_fill(conn, "TCS") == pytest.approx(4.0, abs=0.1)


def test_a_trim_moves_from_the_filled_weight(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 1.0, "r"), at=AT)
    assert stored(conn, "TCS") == ("trim", 3.0, 1.0)
    assert weight_after_fill(conn, "TCS") == pytest.approx(1.0, abs=0.1)


def test_an_exit_trims_to_zero_and_removes_the_position(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 0.0, "r"), at=AT)
    assert stored(conn, "TCS") == ("trim", 3.0, 0.0)
    assert weight_after_fill(conn, "TCS") == 0.0
    assert "TCS" not in book.positions(conn)


def test_exiting_a_stock_with_only_a_queued_add_cancels_the_add(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("SBIN", 0.0, 3.8, "r"), at=AT)
    book.queue_trade(conn, PlannedTrade("SBIN", 3.8, 0.0, "r"), at=AT)
    assert stored(conn, "SBIN") == ("trim", 0.0, 0.0)
    assert weight_after_fill(conn, "SBIN") == 0.0


def test_pending_trades_list_newest_first_with_name_and_fill_date(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 1.0, "Full-run rebalance."), at=AT)
    book.queue_trade(
        conn, PlannedTrade("SBIN", 0.0, 3.8, "Your practice change."), at=datetime(2026, 12, 10, 16, 0, tzinfo=IST)
    )
    pending = book.pending_trades(conn)
    assert [(p.ticker, p.side, p.from_pct, p.to_pct, p.fill_date) for p in pending] == [
        ("SBIN", "add", 0.0, 3.8, "2026-12-11"),
        ("TCS", "trim", 3.0, 1.0, "2026-12-10"),
    ]
    assert pending[0].name == "State Bank of India"
    assert pending[0].reason == "Your practice change."
    assert pending[1].at.startswith("2026-12-10T11:00")


def test_adds_never_take_cash_below_zero(conn: sqlite3.Connection) -> None:
    opened(conn)
    at = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
    for ticker in ("SBIN", "WIPRO", "LT", "ONGC", "CIPLA", "TITAN", "NTPC", "MARUTI"):
        book.queue_trade(conn, PlannedTrade(ticker, 0.0, 10.0, "r"), at=at)
    book.catch_up(conn, closes([*TICKERS, "WIPRO", "LT", "ONGC", "CIPLA", "TITAN", "NTPC", "MARUTI"], DAYS[:2]),
                  today=DAYS[1])  # fmt: skip
    assert book.queued(conn) == []
    assert book.cash(conn) >= 0


def test_a_trim_whose_target_now_needs_more_shares_trades_nothing(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 2.9, "r"), at=datetime(2026, 12, 10, 11, 0, tzinfo=IST))
    book.catch_up(conn, closes(TICKERS, DAYS[:2], price=lambda t, _d: 50.0 if t == "TCS" else PRICE), today=DAYS[1])
    assert book.positions(conn)["TCS"][0] == 300
    assert trades(conn)[-1][2:] == (0.0, 50.0, "filled")


def test_recent_trades_say_when_a_queued_trade_fills(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.queue_trade(conn, PlannedTrade("TCS", 3.0, 5.0, "Your practice change."),
                     at=datetime(2026, 12, 10, 16, 0, tzinfo=IST))  # fmt: skip
    latest = book.recent_trades(conn, {"TCS": 101.5})[0]
    assert (latest.ticker, latest.side, latest.price) == ("TCS", "add", 101.5)
    assert latest.reason == "Your practice change. Fills at the close on 11 Dec."
    assert book.recent_trades(conn, {})[0].price == 0.0
    assert len(book.recent_trades(conn, {})) == 7


# ---- rebalance and drawdown stop -------------------------------------------------------------


def test_a_later_run_queues_a_rebalance_trims_first(conn: sqlite3.Connection) -> None:
    opened(conn)
    book.catch_up(conn, closes(TICKERS, DAYS[:2]), today=DAYS[1])
    conn.commit()
    run2 = seed_run({**P_YES, "INFY": 54, "SBIN": 62}, committed=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    plans = book.rebuild_book(conn, run2, closes(TICKERS, DAYS[:2]), now=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    assert [(p.ticker, p.side, p.to_pct) for p in plans] == [("INFY", "trim", 3.0), ("SBIN", "add", 6.0)]
    assert {q.ticker for q in book.queued(conn)} == {"INFY", "SBIN"}


def crash(conn: sqlite3.Connection) -> dict[str, list[Close]]:
    """Every stock falls 30% on day 2, so the book drops past −8% and the stop turns on."""
    opened(conn)
    prices = closes(TICKERS, DAYS, price=lambda _t, d: PRICE if d == DAYS[0] else PRICE * 0.7)
    book.catch_up(conn, prices, today=DAYS[1])
    return prices


def test_crossing_minus_eight_halves_every_holding_and_turns_the_stop_on(conn: sqlite3.Connection) -> None:
    crash(conn)
    state = book.drawdown_state(conn)
    assert state == book.DrawdownState(active=True, since=DAYS[1].isoformat())
    halves = {q.ticker: q for q in book.queued(conn)}
    assert set(halves) == {"INFY", "HDFCBANK", "RELIANCE", "ICICIBANK", "ITC", "TCS"}
    assert all(q.to_pct == pytest.approx(q.from_pct / 2, abs=0.06) and q.side == "trim" for q in halves.values())
    conn.commit()
    run2 = seed_run({**P_YES, "SBIN": 73}, committed=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    plans = book.rebuild_book(conn, run2, {}, now=datetime(2026, 12, 10, 16, 0, tzinfo=IST))
    assert all(p.side == "trim" for p in plans)  # no adds while the stop is on


def test_the_peak_never_resets_and_the_stop_releases_after_recovery(conn: sqlite3.Connection) -> None:
    prices = crash(conn)
    book.catch_up(conn, prices, today=DAYS[5])
    assert book.drawdown_state(conn).active  # still deep under the peak
    peak = max(p.value for p in book.equity(conn))
    assert peak == book.equity(conn)[0].value
    recovered = closes(TICKERS, DAYS, price=lambda _t, d: PRICE * 0.7 if d <= DAYS[5] else PRICE * 1.3)
    book.catch_up(conn, recovered, today=DAYS[11])
    assert not book.drawdown_state(conn).active
