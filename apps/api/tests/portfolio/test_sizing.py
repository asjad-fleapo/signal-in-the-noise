"""app/portfolio/sizing.py: the size table, the target book, rebalance plans and shock trims."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.portfolio import sizing
from app.portfolio.sizing import Candidate, PlannedTrade, ShockChange

DESIGN_BOOK = Path(__file__).resolve().parents[2] / "app" / "store" / "fixtures" / "portfolio" / "design_book.json"


@pytest.mark.parametrize(
    ("p_yes", "weight"),
    [(1, 0.0), (50, 0.0), (51, 0.0), (52, 2.3), (54, 3.0), (55, 3.4), (58, 4.5), (59, 4.9), (61, 5.6), (62, 6.0),
     (70, 9.0), (72, 9.8), (73, 10.0), (99, 10.0)],
)  # fmt: skip
def test_size_follows_the_table(p_yes: int, weight: float) -> None:
    assert sizing.size(p_yes) == weight


def test_size_reason_is_plain_and_never_advice() -> None:
    assert sizing.size_reason(62) == "62 in 100 is a modest edge, so a modest size: 6% of practice money."
    assert "coin flip" in sizing.size_reason(51)
    assert "capped at 10%" in sizing.size_reason(80)
    for p in range(1, 100):
        assert not any(w in sizing.size_reason(p).lower() for w in ("buy", "sell", "invest"))


def test_target_book_sizes_from_the_chance_highest_first() -> None:
    book = sizing.target_book([Candidate("A", "IT", 54), Candidate("B", "Energy", 62), Candidate("C", "IT", 40)])
    assert book == {"B": 6.0, "A": 3.0}
    assert list(book) == ["B", "A"]


def test_target_book_cuts_to_sector_room_and_skips_under_one_point() -> None:
    banks = [Candidate(f"B{i}", "Banking", 73) for i in range(3)]
    book = sizing.target_book([*banks, Candidate("B3", "Banking", 99), Candidate("X", "IT", 54)])
    assert book == {"B3": 10.0, "B0": 10.0, "B1": 10.0, "X": 3.0}  # B2 had no room left in Banking


def test_target_book_keeps_the_cash_floor() -> None:
    book = sizing.target_book([Candidate(f"S{i:02d}", f"Sector{i}", 73) for i in range(12)])
    assert sum(book.values()) == pytest.approx(90.0)
    assert len(book) == 9


def test_target_book_partial_room_is_used_when_at_least_one_point() -> None:
    book = sizing.target_book([Candidate("A", "Banking", 73), Candidate("B", "Banking", 73),
                               Candidate("C", "Banking", 62), Candidate("D", "Banking", 54)])  # fmt: skip
    assert book == {"A": 10.0, "B": 10.0, "C": 6.0, "D": 3.0}
    book = sizing.target_book([Candidate("A", "Banking", 73), Candidate("B", "Banking", 73),
                               Candidate("C", "Banking", 72), Candidate("D", "Banking", 54)])  # fmt: skip
    assert book == {"A": 10.0, "B": 10.0, "C": 9.8}  # 0.2 left for D: under 1 point, skipped


def test_target_book_stops_at_twenty_holdings() -> None:
    book = sizing.target_book([Candidate(f"S{i:02d}", f"Sector{i}", 53) for i in range(25)])
    assert len(book) == sizing.MAX_HOLDINGS


def test_planned_trade_side() -> None:
    assert PlannedTrade("A", 0.0, 3.0, "r").side == "add"
    assert PlannedTrade("A", 3.0, 1.0, "r").side == "trim"


def test_plan_rebalance_trims_first_and_skips_small_changes() -> None:
    plans = sizing.plan_rebalance({"A": 5.0, "B": 6.0, "C": 3.0}, {"A": 9.0, "B": 2.0, "C": 3.5, "D": 4.0})
    assert [(p.ticker, p.side, p.to_pct) for p in plans] == [("B", "trim", 2.0), ("A", "add", 9.0), ("D", "add", 4.0)]


def test_plan_rebalance_exits_a_stock_the_rule_no_longer_holds() -> None:
    plans = sizing.plan_rebalance({"A": 5.0, "B": 0.6}, {})
    assert [(p.ticker, p.to_pct) for p in plans] == [("A", 0.0)]


def test_plan_rebalance_makes_no_adds_while_the_stop_is_on() -> None:
    plans = sizing.plan_rebalance({"A": 5.0, "B": 6.0}, {"A": 9.0, "B": 2.0}, buys_allowed=False)
    assert [(p.ticker, p.side) for p in plans] == [("B", "trim")]


def test_resize_after_shock_matches_the_design_book() -> None:
    data = json.loads(DESIGN_BOOK.read_text(encoding="utf-8"))
    weight = {h["ticker"]: h["weight_pct"] for h in data["holdings"]}
    example = data["shock_example"]
    changes = [ShockChange(c["ticker"], c["before"], c["after"], weight[c["ticker"]]) for c in example["changes"]]
    trims = sizing.resize_after_shock(changes, example["label"])
    expected = {c["ticker"]: c["expected_to_pct"] for c in example["changes"] if c["expected_to_pct"] is not None}
    assert {t.ticker: t.to_pct for t in trims} == expected
    assert all(t.side == "trim" and t.reason.startswith("RBI repo +50 bps: chance") for t in trims)
    banking = {h["ticker"] for h in data["holdings"] if h["sector"] == "Banking"}
    after = {**weight, **{t.ticker: t.to_pct for t in trims}}
    assert sum(after[t] for t in banking) == pytest.approx(example["expected_banking_after_pct"])


def test_resize_after_shock_never_adds() -> None:
    changes = [ShockChange("A", before, after, 8.0) for before in range(1, 100, 3) for after in range(1, 100, 3)]
    for trim in sizing.resize_after_shock(changes, "Shock"):
        assert trim.to_pct < trim.from_pct
    assert sizing.resize_after_shock([ShockChange("A", 47, 60, 0.0), ShockChange("B", 54, 70, 3.0)], "Shock") == []


def test_design_book_adds_up_to_one_hundred() -> None:
    data = json.loads(DESIGN_BOOK.read_text(encoding="utf-8"))
    assert sum(h["weight_pct"] for h in data["holdings"]) + data["cash_pct"] == pytest.approx(100.0)
