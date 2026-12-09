"""app/portfolio/metrics.py: Sharpe null until 20 returns, the never-reset peak, weights that add up, assembly."""

from __future__ import annotations

import statistics

import pytest

from app.domain.models import EquityPoint, Limit, Trade
from app.portfolio import metrics
from app.portfolio.metrics import HeldStock

LIMITS = [Limit(key="position", label="Largest single stock", current=0, limit=10, detail="x", state="ok")]


def series(n: int, step: float = 0.001) -> list[float]:
    """`n` equity values that grow by alternating steps (so returns have a spread)."""
    values = [1_000_000.0]
    for i in range(n - 1):
        values.append(values[-1] * (1 + (step if i % 2 else -step / 2)))
    return values


def test_daily_returns() -> None:
    assert metrics.daily_returns([100.0, 110.0, 99.0]) == pytest.approx([0.1, -0.1])
    assert metrics.daily_returns([100.0]) == []


def test_sharpe_is_null_and_counts_down_until_twenty_returns() -> None:
    for n in range(1, 21):
        values = series(n)
        assert metrics.sharpe(values) is None
        assert metrics.sharpe_ready_in_days(values) == 20 - (n - 1)
    ready = series(21)
    assert metrics.sharpe_ready_in_days(ready) == 0
    assert metrics.sharpe(ready) is not None


def test_sharpe_matches_the_formula() -> None:
    values = series(30)
    excess = [r - 0.065 / 252 for r in metrics.daily_returns(values)]
    expected = round(statistics.fmean(excess) / statistics.stdev(excess) * 252**0.5, 2)
    assert metrics.sharpe(values) == expected


def test_sharpe_without_spread_is_null() -> None:
    assert metrics.sharpe([100.0] * 25) is None


def test_drawdown_is_measured_from_the_all_time_peak_which_never_resets() -> None:
    assert metrics.drawdown_pct([], 1_000_000) == 0.0
    assert metrics.peak([], 1_000_000) == 1_000_000
    assert metrics.drawdown_pct([100.0, 110.0, 99.0], 100) == -10.0
    assert metrics.drawdown_pct([100.0, 110.0, 99.0, 105.0], 100) == pytest.approx(-4.5)
    assert metrics.peak([100.0, 110.0, 99.0, 105.0], 100) == 110.0
    assert metrics.drawdown_pct([100.0, 120.0], 100) == 0.0


def test_max_drawdown() -> None:
    assert metrics.max_drawdown_pct([100.0, 110.0, 88.0, 120.0, 108.0]) == -20.0
    assert metrics.max_drawdown_pct([]) == 0.0


def test_weights_and_cash_always_add_up_to_one_hundred() -> None:
    values = {f"S{i}": 1_000_000 / 3 * 0.9 / 7 for i in range(7)}
    weights, cash = metrics.weights(values, 1_000_000 / 3)
    assert sum(weights.values()) + cash == pytest.approx(100.0, abs=1e-9)
    assert metrics.weights({"A": 0.0}, 0.0) == ({"A": 0.0}, 100.0)


def test_build_portfolio_for_an_empty_book() -> None:
    p = metrics.build_portfolio(
        started_on="", start_value=1_000_000, cash=1_000_000, held=[], equity=[], trades=[], limits=LIMITS, drawdown=0.0
    )
    assert (p.day, p.value, p.change_pct, p.cash_pct, p.sharpe, p.sharpe_ready_in_days) == (
        0,
        1_000_000,
        0,
        100,
        None,
        20,
    )
    assert (p.peak_value, p.nifty_change_pct, p.holdings, p.sectors, p.mode) == (1_000_000, 0.0, [], [], "live")


def test_build_portfolio_marks_holdings_and_rounds_money_to_rupees() -> None:
    held = [
        HeldStock("TCS", 10, 3000.0, 3300.0, 54),
        HeldStock("INFY", 50, 1500.0, 1500.0, 70),
        HeldStock("HDFCBANK", 1, 0.0, 99.5, 62),
    ]
    equity = [EquityPoint(date="2026-12-09", value=100_000.0, nifty=100_000.0),
              EquityPoint(date="2026-12-10", value=101_000.4, nifty=99_500.0)]  # fmt: skip
    trade = Trade(
        at="2026-12-09T15:45:00+05:30", ticker="TCS", side="add", from_pct=0, to_pct=3, price=3000, reason="r"
    )
    p = metrics.build_portfolio(
        started_on="2026-12-09", start_value=100_000, cash=10_000.4, held=held, equity=equity, trades=[trade],
        limits=LIMITS, drawdown=0.0,
    )  # fmt: skip
    assert [h.ticker for h in p.holdings] == ["INFY", "TCS", "HDFCBANK"]
    tcs = p.holdings[1]
    assert (tcs.name, tcs.sector, tcs.value, tcs.pnl_pct, tcs.p_yes) == (
        "Tata Consultancy Services",
        "IT",
        33_000,
        10.0,
        54,
    )
    assert p.holdings[2].pnl_pct == 0.0  # no average price: no made-up gain
    assert sum(h.weight_pct for h in p.holdings) + p.cash_pct == pytest.approx(100.0, abs=0.1)
    assert p.value == 118_100  # whole rupees
    assert (p.day, p.nifty_change_pct, p.peak_value) == (2, -0.5, 118_100)  # never below the current value
    assert [s.name for s in p.sectors] == ["IT", "Banking"]
    assert p.equity[1].value == 101_000
    assert p.trades == [trade]
