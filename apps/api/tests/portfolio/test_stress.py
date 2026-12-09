"""app/portfolio/stress.py: the factor model on the design book, the de-risk plan, betas and labels."""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.data.prices import Close
from app.domain.models import StressResult
from app.portfolio import stress as st
from app.portfolio.limits import DRAWDOWN_STOP_PCT
from app.portfolio.stress import Position, Shocks

DESIGN = json.loads((st.BETAS_PATH.parent / "design_book.json").read_text(encoding="utf-8"))
BOOK = [Position(h["ticker"], h["sector"], h["weight_pct"], h["beta"]) for h in DESIGN["holdings"]]
CASH = float(DESIGN["cash_pct"])
FORBIDDEN = ("sell", "buy", "you should", "exit", "reduce your")


def by_key(drawdown: float = 0.0) -> dict[str, StressResult]:
    return {r.key: r for r in st.run_presets(BOOK, cash_pct=CASH, drawdown_pct=drawdown)}


# ---------- the design book ----------


def test_design_book_adds_up_to_100() -> None:
    assert sum(p.weight_pct for p in BOOK) + CASH == pytest.approx(100.0)


@pytest.mark.parametrize("key", ["repo_50", "nifty_10", "it_15", "inr_5"])
def test_presets_reproduce_the_design_numbers(key: str) -> None:
    assert by_key()[key].portfolio_pct == pytest.approx(DESIGN["expected_stress_pct"][key], abs=0.1)


def test_unrounded_moves_match_the_logic_doc_check() -> None:
    moves = [round(st.book_return(BOOK, p.shocks), 2) for p in st.PRESETS]
    assert moves == [-3.10, -8.38, -2.94, 0.59]


def test_presets_are_in_screen_order_with_their_shocks() -> None:
    results = st.run_presets(BOOK, cash_pct=CASH, drawdown_pct=0.0)
    assert [r.key for r in results] == ["repo_50", "nifty_10", "it_15", "inr_5"]
    assert [r.shocks for r in results] == [
        {"repo_bps": 50},
        {"nifty_pct": -10},
        {"sector.IT": -15},
        {"usdinr_pct": 5},
    ]


# ---------- stop, plan and wording ----------


def test_market_fall_breaches_the_stop_and_plans_trims_that_add_up() -> None:
    r = by_key()["nifty_10"]
    assert r.breaches_stop
    assert r.plan is not None
    to = {c.ticker: c.to_pct for c in r.plan}
    cash_after = CASH + sum(c.from_pct - c.to_pct for c in r.plan)
    assert sum(to.get(p.ticker, p.weight_pct) for p in BOOK) + cash_after == pytest.approx(100.0, abs=0.1)
    assert all(c.to_pct < c.from_pct for c in r.plan)  # only trims
    assert cash_after == pytest.approx(30.0, abs=0.05)
    assert r.after_plan_pct is not None
    assert r.after_plan_pct > DRAWDOWN_STOP_PCT


def test_market_fall_plan_matches_the_frame() -> None:
    plan = by_key()["nifty_10"].plan or []
    assert [(c.ticker, c.from_pct, c.to_pct) for c in plan] == [
        ("SBIN", 5.0, 3.0),
        ("AXISBANK", 4.5, 2.7),
        ("LT", 7.4, 4.4),
        ("ICICIBANK", 7.5, 4.5),
        ("RELIANCE", 9.2, 7.0),
    ]
    assert by_key()["nifty_10"].after_plan_pct == -7.0


@pytest.mark.parametrize("key", ["repo_50", "it_15", "inr_5"])
def test_inside_the_stop_the_rule_would_do_nothing(key: str) -> None:
    r = by_key()[key]
    assert (r.breaches_stop, r.plan, r.after_plan_pct) == (False, None, None)
    assert r.plan_text is not None
    assert "the rule would do nothing" in r.plan_text


def test_existing_drawdown_counts_towards_the_stop() -> None:
    assert not by_key(0.0)["repo_50"].breaches_stop
    deep = by_key(-5.0)["repo_50"]
    assert deep.breaches_stop
    assert deep.plan
    assert deep.after_plan_pct is not None
    assert deep.after_plan_pct + -5.0 > DRAWDOWN_STOP_PCT


@pytest.mark.parametrize("drawdown", [0.0, -5.0])
def test_plan_text_is_conditional_and_never_says_sell(drawdown: float) -> None:
    for r in by_key(drawdown).values():
        text = (r.plan_text or "").lower()
        assert text
        assert not any(word in text for word in FORBIDDEN)
        assert ("the rule would trim" in text) == r.breaches_stop


def test_breach_text_names_the_stop_cash_and_after_number() -> None:
    text = by_key()["nifty_10"].plan_text or ""
    assert "fall 8.4%" in text
    assert "−8% stop" in text
    assert "from 18% to 30%" in text
    assert "−7.0%" in text


def test_gain_and_no_move_wording() -> None:
    assert "would rise 0.6%" in (by_key()["inr_5"].plan_text or "")
    flat = st.run_stress([], Shocks(nifty_pct=-10), key="k", label="L", cash_pct=100.0, drawdown_pct=0.0)
    assert (flat.portfolio_pct, flat.breaches_stop, flat.worst) == (0.0, False, [])
    assert flat.plan_text == "L: the practice book would not move, so the rule would do nothing."


def test_single_trim_says_holding() -> None:
    one = [Position("SBIN", "Banking", 80.0, 1.0)]
    r = st.run_stress(one, Shocks(nifty_pct=-12), key="k", label="L", cash_pct=20.0, drawdown_pct=0.0)
    assert r.plan is not None
    assert len(r.plan) == 1
    assert "trim 1 holding," in (r.plan_text or "")


def test_with_cash_already_at_30_the_rule_keeps_trimming_until_inside_the_stop() -> None:
    book = [Position("A", "Banking", 35.0, 1.5), Position("B", "IT", 35.0, 1.0)]
    plan = st.de_risk_plan(book, Shocks(nifty_pct=-10), cash_pct=30.0, drawdown_pct=0.0)
    assert [(c.ticker, c.to_pct) for c in plan] == [("A", 21.0)]  # one full 40% trim is enough


def test_plan_stops_when_holdings_run_out_even_if_still_past_the_stop() -> None:
    book = [Position("A", "Banking", 90.0, 1.8)]
    r = st.run_stress(book, Shocks(nifty_pct=-30), key="k", label="L", cash_pct=10.0, drawdown_pct=-7.0)
    assert r.plan is not None
    assert r.after_plan_pct is not None
    assert r.after_plan_pct + -7.0 <= DRAWDOWN_STOP_PCT  # still breached: the screen shows it honestly


def test_plan_skips_trims_too_small_to_show_and_never_touches_winners() -> None:
    book = [
        Position("TINY", "Banking", 0.1, 1.8),
        Position("WIN", "IT", 30.0, 1.0),
        Position("BIG", "Banking", 69.9, 1.0),
    ]
    s = Shocks(repo_bps=200, usdinr_pct=10)  # banks fall, IT rises
    plan = st.de_risk_plan(book, s, cash_pct=0.0, drawdown_pct=0.0)
    assert [c.ticker for c in plan] == ["BIG"]


# ---------- worst hit ----------


def test_worst_rows_plus_others_plus_cash_add_up_to_the_whole_book() -> None:
    for preset in st.PRESETS:
        r = by_key()[preset.key]
        listed = {str(w["ticker"]) for w in r.worst}
        rows = sum(st.contribution(p, preset.shocks) for p in BOOK if p.ticker in listed)
        others = sum(st.contribution(p, preset.shocks) for p in BOOK if p.ticker not in listed)
        cash = 0.0
        assert round(rows + others + cash, 1) == r.portfolio_pct
        assert sum(float(w["cost_pct"]) for w in r.worst) == pytest.approx(rows, abs=0.02)


def test_worst_are_the_three_lowest_returns() -> None:
    r = by_key()["nifty_10"]
    assert [(w["ticker"], w["pct"]) for w in r.worst] == [("SBIN", -13.0), ("AXISBANK", -12.5), ("LT", -12.0)]
    assert r.worst[0]["weight_pct"] == 5.0
    assert r.worst[0]["cost_pct"] == -0.65


# ---------- model terms ----------


def test_each_term_of_the_model() -> None:
    bank = Position("X", "Banking", 10.0, 1.2)
    it = Position("Y", "IT", 10.0, 0.8)
    unknown = Position("Z", "Shipping", 10.0, 1.0)
    assert st.stock_return(bank, Shocks(nifty_pct=-10)) == pytest.approx(-12.0)
    assert st.stock_return(bank, Shocks(repo_bps=25)) == pytest.approx(-3.4)
    assert st.stock_return(unknown, Shocks(repo_bps=25)) == pytest.approx(st.DEFAULT_RATE_SENS)
    assert st.stock_return(it, Shocks(usdinr_pct=1)) == pytest.approx(0.7)
    assert st.stock_return(bank, Shocks(usdinr_pct=1)) == 0.0
    assert st.stock_return(it, Shocks(sector={"IT": -10})) == pytest.approx(-10.0)
    assert st.stock_return(bank, Shocks(sector={"IT": -10})) == pytest.approx(st.SPILL * 1.2 * -10)


def test_terms_add_up() -> None:
    p = BOOK[0]
    parts = [Shocks(nifty_pct=-5), Shocks(repo_bps=25), Shocks(usdinr_pct=2), Shocks(sector={"Energy": -4})]
    whole = Shocks(nifty_pct=-5, repo_bps=25, usdinr_pct=2, sector={"Energy": -4})
    assert st.stock_return(p, whole) == pytest.approx(sum(st.stock_return(p, s) for s in parts))


def test_every_universe_sector_has_a_rate_sensitivity() -> None:
    from app.data.universe import SECTORS

    assert set(SECTORS) == set(st.RATE_SENS)
    assert set(st.FX_SENS) <= set(SECTORS)


def test_shocks_flatten_and_empty() -> None:
    assert Shocks().is_empty()
    assert Shocks(sector={"IT": 0}).is_empty()
    assert Shocks(nifty_pct=-5, sector={"IT": -3}).as_dict() == {"nifty_pct": -5, "sector.IT": -3}


def test_custom_label_reads_like_the_screen() -> None:
    s = Shocks(nifty_pct=-5, repo_bps=25, usdinr_pct=2, sector={"IT": -10, "Pharma": 0})
    assert st.custom_label(s) == "NIFTY −5%, repo +25 bps, rupee −2%, IT −10%"
    assert st.custom_label(Shocks(usdinr_pct=-3.5)) == "rupee +3.5%"
    assert st.custom_label(Shocks()) == "No change"


def test_signed_formatting() -> None:
    assert (st.signed(0.6), st.signed(-8.38), st.signed(0.0), st.STOP_TEXT) == ("+0.6%", "−8.4%", "0.0%", "−8%")


# ---------- betas ----------


def series(n: int, step: float = 1.0, wiggle: float = 0.01) -> tuple[list[Close], list[Close]]:
    """An index with alternating daily returns and a stock that moves `step` times as much."""
    d0 = date(2026, 1, 1)
    idx, stk = [100.0], [100.0]
    for i in range(n):
        r = wiggle if i % 2 == 0 else -wiggle / 2
        idx.append(idx[-1] * (1 + r))
        stk.append(stk[-1] * (1 + step * r))
    days = [(d0 + timedelta(days=i)).isoformat() for i in range(n + 1)]
    return (
        [{"date": d, "close": c} for d, c in zip(days, stk, strict=True)],
        [{"date": d, "close": c} for d, c in zip(days, idx, strict=True)],
    )


def test_estimate_beta_recovers_the_slope() -> None:
    stock, index = series(120, step=1.5)
    assert st.estimate_beta(stock, index) == 1.5


def test_estimate_beta_is_clipped() -> None:
    assert st.estimate_beta(*series(120, step=3.0)) == st.BETA_MAX
    assert st.estimate_beta(*series(120, step=0.1)) == st.BETA_MIN


def test_estimate_beta_uses_only_shared_dates_and_the_window() -> None:
    stock, index = series(400, step=1.2)
    junk: list[Close] = [{"date": "2030-01-01", "close": 1.0}]  # a date the index lacks is ignored
    assert st.estimate_beta([*stock, *junk], index) == 1.2
    assert st.estimate_beta(stock[50:], index, window=250) == 1.2
    assert st.estimate_beta(stock[-30:], index) == st.DEFAULT_BETA  # only 29 shared returns


def test_estimate_beta_falls_back_on_short_or_flat_history() -> None:
    assert st.estimate_beta(*series(10)) == st.DEFAULT_BETA
    stock, index = series(120)
    flat = [{"date": c["date"], "close": 100.0} for c in index]
    assert st.estimate_beta(stock, flat) == st.DEFAULT_BETA  # type: ignore[arg-type]


def test_clip_beta() -> None:
    assert (st.clip_beta(math.nan), st.clip_beta(math.inf), st.clip_beta(5.0), st.clip_beta(0.0)) == (
        st.DEFAULT_BETA,
        st.DEFAULT_BETA,
        st.BETA_MAX,
        st.BETA_MIN,
    )


def test_load_betas_reads_the_shipped_file() -> None:
    betas = st.load_betas()
    assert len(betas) == 40
    assert all(st.BETA_MIN <= b <= st.BETA_MAX for b in betas.values())


@pytest.mark.parametrize("content", [None, "not json", '{"no_betas": {}}', '{"betas": [1, 2]}', "[1]"])
def test_load_betas_falls_back_to_empty(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "betas.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert st.load_betas(path) == {}


def test_load_betas_skips_bad_values_and_clips(tmp_path: Path) -> None:
    path = tmp_path / "betas.json"
    path.write_text(json.dumps({"betas": {"A": 1.1, "B": "x", "C": True, "D": 9, "E": None}}), encoding="utf-8")
    assert st.load_betas(path) == {"A": 1.1, "D": st.BETA_MAX}


def test_beta_of_defaults_to_one() -> None:
    assert st.beta_of("NEW", {}) == st.DEFAULT_BETA
    assert st.beta_of("A", {"A": 1.3}) == 1.3
