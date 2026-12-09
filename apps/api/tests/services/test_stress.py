"""app/services/stress.py: presets on the live paper book, the per-book cache, betas and custom runs."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest

from app.data import universe
from app.data.universe import IST
from app.domain.models import Holding, Portfolio
from app.portfolio import stress as model
from app.portfolio.stress import Shocks
from app.services import portfolio as book_svc
from app.services import stress as svc
from tests.portfolio.seed import BASE, P_YES, closes, seed_run, trading_days

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
DESIGN = json.loads((model.BETAS_PATH.parent / "design_book.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def prices(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    book_svc.reset_cache()
    svc.reset_cache()
    monkeypatch.setattr(book_svc, "load_closes", lambda tickers: closes([*P_YES, *tickers], trading_days(BASE, 2)))
    monkeypatch.setattr(universe, "now_ist", lambda: NOW)
    yield
    book_svc.reset_cache()
    svc.reset_cache()


def design_portfolio(drawdown: float = 0.0) -> Portfolio:
    """The design book as a `Portfolio` (only the fields the stress service reads matter)."""
    holdings = [
        Holding(
            ticker=h["ticker"], name=h["ticker"], sector=h["sector"], weight_pct=h["weight_pct"],
            value=h["weight_pct"] * 10_000, qty=1, avg_price=1, last_price=1, pnl_pct=0, p_yes=50,
        )
        for h in DESIGN["holdings"]
    ]  # fmt: skip
    return Portfolio(
        started_on="2026-12-09", day=1, start_value=1_000_000, value=1_000_000, change_pct=0, nifty_change_pct=0,
        cash_pct=DESIGN["cash_pct"], sharpe_ready_in_days=19, drawdown_pct=drawdown, peak_value=1_000_000,
        limits=[], holdings=holdings, sectors=[], equity=[], trades=[],
    )  # fmt: skip


@pytest.fixture
def design(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve the design book with its own betas instead of the live book."""
    monkeypatch.setattr(svc, "get_portfolio", design_portfolio)
    monkeypatch.setattr(svc, "_betas", {h["ticker"]: h["beta"] for h in DESIGN["holdings"]})


@pytest.mark.usefixtures("design")
def test_presets_on_the_design_book() -> None:
    report = svc.preset_report()
    assert [r.portfolio_pct for r in report.results] == [-3.1, -8.4, -2.9, 0.6]
    assert report.as_of == "2026-12-10T11:00:00+05:30"


@pytest.mark.usefixtures("design")
def test_custom_run_uses_the_built_label_or_the_given_one() -> None:
    r = svc.custom(Shocks(nifty_pct=-10))
    assert (r.key, r.label, r.portfolio_pct, r.breaches_stop) == ("custom", "NIFTY −10%", -8.4, True)
    assert svc.custom(Shocks(repo_bps=50), "My test").label == "My test"


def test_empty_book_before_any_run_moves_nothing() -> None:
    report = svc.preset_report()
    assert [(r.portfolio_pct, r.breaches_stop, r.plan) for r in report.results] == [(0.0, False, None)] * 4


def test_results_come_from_the_live_book_and_change_after_a_paper_trade(monkeypatch: pytest.MonkeyPatch) -> None:
    run_id = seed_run()
    before = svc.preset_report()
    held = book_svc.get_portfolio().holdings
    assert held
    assert any(r.portfolio_pct != 0 for r in before.results)
    assert svc.preset_report() is before  # same book: served from the cache

    target = next(h for h in held if h.ticker == "TCS").weight_pct + 3
    book_svc.paper_trade("TCS", target, universe.forecast_id(run_id, "TCS"))
    # the next session's close fills the queued trade
    monkeypatch.setattr(book_svc, "load_closes", lambda tickers: closes([*P_YES, *tickers], trading_days(BASE, 3)))
    monkeypatch.setattr(universe, "now_ist", lambda: datetime(2026, 12, 11, 16, 0, tzinfo=IST))
    book_svc.reset_cache()
    assert book_svc.get_portfolio().holdings != held
    after = svc.preset_report()
    assert after is not before
    assert [r.portfolio_pct for r in after.results] != [r.portfolio_pct for r in before.results]


def test_book_key_tracks_weights_cash_and_drawdown() -> None:
    base = design_portfolio()
    assert svc._book_key(base) == svc._book_key(design_portfolio())
    assert svc._book_key(base) != svc._book_key(design_portfolio(drawdown=-1.0))


def test_betas_load_once_and_fall_back_to_one(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[Path] = []
    real = model.load_betas

    def missing() -> dict[str, float]:
        calls.append(tmp_path)
        return real(tmp_path / "nope.json")

    monkeypatch.setattr(model, "load_betas", missing)
    assert svc.betas() == {}
    assert svc.betas() == {}
    assert len(calls) == 1
    positions = svc.positions_of(design_portfolio(), svc.betas())
    assert {p.beta for p in positions} == {model.DEFAULT_BETA}


def test_shipped_betas_are_used_for_the_live_book() -> None:
    positions = svc.positions_of(design_portfolio(), svc.betas())
    assert {p.ticker: p.beta for p in positions} == {p.ticker: model.load_betas()[p.ticker] for p in positions}
