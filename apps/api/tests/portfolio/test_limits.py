"""app/portfolio/limits.py: trade checks, the three meters at ok / near / breach, and the drawdown rule."""

from __future__ import annotations

import pytest

from app.portfolio import limits
from app.portfolio.limits import Refusal

DESIGN = {
    "RELIANCE": 9.2, "INFY": 8.1, "ICICIBANK": 7.5, "LT": 7.4, "BHARTIARTL": 6.8, "HDFCBANK": 6.0, "SUNPHARMA": 5.6,
    "TCS": 5.0, "ITC": 4.2, "SBIN": 5.0, "AXISBANK": 4.5, "KOTAKBANK": 4.0, "MARUTI": 3.2, "NTPC": 3.0, "TITAN": 2.5,
}  # fmt: skip


def check(ticker: str, target: float, weights: dict[str, float] | None = None, **kw: object) -> Refusal | None:
    w = DESIGN if weights is None else weights
    cash = kw.pop("cash_pct", round(100 - sum(w.values()), 2))
    active = bool(kw.pop("drawdown_active", False))
    return limits.check_trade(ticker, target, weights=w, cash_pct=float(cash), drawdown_active=active)  # type: ignore[arg-type]


def test_pct_formats_one_decimal_without_trailing_zero() -> None:
    assert limits.pct(3.0) == "3%"
    assert limits.pct(7.46) == "7.5%"


def test_trade_inside_every_limit_is_allowed() -> None:
    assert check("RELIANCE", 10.0) is None
    assert check("HDFCBANK", 9.0) is None  # Banking 27 - 6 + 9 = 30: exactly at the limit is fine


def test_a_trim_is_always_allowed_even_with_the_stop_on() -> None:
    assert check("HDFCBANK", 2.0, drawdown_active=True) is None
    assert check("HDFCBANK", 6.0, drawdown_active=True) is None


def test_sector_limit_refuses_and_says_the_most_allowed() -> None:
    refusal = check("HDFCBANK", 12.0)
    assert refusal == Refusal(
        "limit_sector",
        "Banking is at 27% of the 30% limit, so the most we can add to HDFC Bank is 3% (up to 9%).",
        9.0,
    )


def test_position_limit_refuses_above_ten() -> None:
    refusal = check("RELIANCE", 10.5)
    assert refusal is not None
    assert (refusal.code, refusal.max_allowed_pct) == ("limit_position", 10.0)
    assert "at most 10%" in refusal.detail


def test_cash_floor_binds_as_a_position_refusal() -> None:
    refusal = check("TCS", 8.0, {"TCS": 2.0, "INFY": 9.0}, cash_pct=12.0)
    assert refusal is not None
    assert (refusal.code, refusal.max_allowed_pct) == ("limit_position", 4.0)
    assert "stays in cash" in refusal.detail


def test_drawdown_stop_refuses_adds_at_the_current_weight() -> None:
    refusal = check("TITAN", 3.5, drawdown_active=True)
    assert refusal is not None
    assert (refusal.code, refusal.max_allowed_pct) == ("drawdown_stop", 2.5)
    assert "paused" in refusal.detail


def test_twenty_holdings_refuses_a_new_stock() -> None:
    weights = dict.fromkeys([*DESIGN, "WIPRO", "HCLTECH", "ONGC", "CIPLA", "NESTLEIND"], 2.0)
    refusal = check("ASIANPAINT", 2.0, weights)
    assert refusal is not None
    assert (refusal.code, refusal.max_allowed_pct) == ("limit_position", 0.0)
    assert check("RELIANCE", 3.0, weights) is None  # an existing holding may still grow


def test_a_sector_already_over_its_limit_allows_no_add() -> None:
    refusal = check("SBIN", 6.0, {"SBIN": 5.0, "HDFCBANK": 10.0, "ICICIBANK": 10.0, "AXISBANK": 8.0})
    assert refusal is not None
    assert (refusal.code, refusal.max_allowed_pct) == ("limit_sector", 5.0)


@pytest.mark.parametrize(("weight", "state"), [(8.9, "ok"), (9.0, "near"), (10.0, "near"), (10.1, "breach")])
def test_position_meter_boundaries(weight: float, state: str) -> None:
    meter = limits.limits_view({"INFY": weight}, drawdown_pct=0.0, drawdown_active=False, day=1)[0]
    assert (meter.key, meter.current, meter.limit, meter.state) == ("position", weight, 10.0, state)
    assert meter.detail == f"Infosys is the largest holding at {limits.pct(weight)} of the 10% limit."


@pytest.mark.parametrize(("weight", "state"), [(26.9, "ok"), (27.0, "near"), (30.0, "near"), (30.1, "breach")])
def test_sector_meter_boundaries(weight: float, state: str) -> None:
    weights = {"HDFCBANK": 9.0, "ICICIBANK": 9.0, "SBIN": round(weight - 18.0, 1)}
    meter = limits.limits_view(weights, drawdown_pct=0.0, drawdown_active=False, day=1)[1]
    assert (meter.key, meter.current, meter.state) == ("sector", weight, state)
    assert meter.detail.startswith("Banking is the biggest sector")


@pytest.mark.parametrize(("dd", "state"), [(0.0, "ok"), (-5.9, "ok"), (-6.0, "near"), (-7.9, "near"), (-8.0, "breach")])
def test_drawdown_meter_boundaries(dd: float, state: str) -> None:
    meter = limits.limits_view({}, drawdown_pct=dd, drawdown_active=False, day=3)[2]
    assert (meter.key, meter.current, meter.limit, meter.state) == ("drawdown", dd, -8.0, state)
    assert meter.detail.startswith("Day 3: practice money")


def test_drawdown_meter_stays_breach_while_the_stop_is_on() -> None:
    meter = limits.limits_view({}, drawdown_pct=-7.0, drawdown_active=True, day=9)[2]
    assert meter.state == "breach"
    assert meter.detail.endswith("The stop is on: new adds are paused.")


def test_empty_book_meters_are_ok_with_plain_labels() -> None:
    meters = limits.limits_view({}, drawdown_pct=0.0, drawdown_active=False, day=0)
    assert [m.key for m in meters] == ["position", "sector", "drawdown"]
    assert [m.label for m in meters] == ["Largest single stock", "Biggest sector", "Dip from the highest point"]
    assert all(m.state == "ok" and m.current == 0 for m in meters)
    assert meters[0].detail == "No paper holdings yet."
    assert meters[2].detail == "Day 0: practice money is at its highest point so far. The stop is at −8%."


def test_drawdown_trigger_and_release() -> None:
    assert limits.drawdown_triggers(-8.0, active=False)
    assert not limits.drawdown_triggers(-7.9, active=False)
    assert not limits.drawdown_triggers(-9.0, active=True)
    assert limits.drawdown_releases(-5.9, 5)
    assert not limits.drawdown_releases(-6.0, 9)
    assert not limits.drawdown_releases(-2.0, 4)


def test_halve_book_cuts_every_holding_by_half() -> None:
    plans = limits.halve_book({"A": 9.2, "B": 0.0, "C": 5.0})
    assert [(p.ticker, p.from_pct, p.to_pct, p.reason) for p in plans] == [
        ("A", 9.2, 4.6, "Drawdown stop −8%"),
        ("C", 5.0, 2.5, "Drawdown stop −8%"),
    ]
