"""models.py: contract validation rules that guard the API shape."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from models import Backtest, Cost, Forecast, IndexTick, MarketStrip, Mood, Run


def _forecast(**overrides: object) -> Forecast:
    data: dict[str, object] = {
        "id": "F-0281",
        "run_id": 7,
        "ticker": "HDFCBANK",
        "name": "HDFC Bank",
        "sector": "Banks",
        "question": "Beats NIFTY 50 by 6 Jan 2027?",
        "p_yes": 62,
        "p_raw": 65,
        "band": (55, 68),
        "committed_at": "2026-12-09T10:00:00+05:30",
        "price": 1712.4,
        "change_pct": 0.4,
    }
    data.update(overrides)
    return Forecast.model_validate(data)


def test_forecast_defaults() -> None:
    f = _forecast()
    assert f.version == 1
    assert f.status == "open"
    assert f.prev is None
    assert f.band == (55, 68)


@pytest.mark.parametrize("p_yes", [0, 100, -5])
def test_forecast_p_yes_must_be_1_to_99(p_yes: int) -> None:
    with pytest.raises(ValidationError):
        _forecast(p_yes=p_yes)


@pytest.mark.parametrize("p_raw", [-1, 101])
def test_forecast_p_raw_must_be_0_to_100(p_raw: int) -> None:
    with pytest.raises(ValidationError):
        _forecast(p_raw=p_raw)


def test_forecast_rejects_unknown_status() -> None:
    with pytest.raises(ValidationError):
        _forecast(status="maybe")


def test_index_tick_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError):
        IndexTick(key="DOW", label="DOW", value=1.0)  # type: ignore[arg-type]


def test_market_strip_roundtrip() -> None:
    strip = MarketStrip(
        as_of="2026-12-09T15:30:00+05:30",
        market_open=False,
        delayed_minutes=0,
        stale=False,
        indices=[IndexTick(key="NIFTY50", label="NIFTY 50", value=26142.35, change_pct=0.42)],
        mood=Mood(key="calm", text={"en": "calm", "hi": "शांत"}),
    )
    assert MarketStrip.model_validate(strip.model_dump()) == strip


def test_mood_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError):
        Mood(key="panic", text={"en": "x", "hi": "y"})  # type: ignore[arg-type]


def test_run_has_zero_cost_by_default() -> None:
    run = Run(
        id=1,
        kind="full",
        status="done",
        started_at="2026-12-09T09:00:00+05:30",
        resolves_on="2027-01-06",
        stocks_done=40,
        stocks_total=40,
        model={"provider": "anthropic", "model": "claude"},  # type: ignore[arg-type]
    )
    assert run.cost == Cost()
    assert run.horizon_weeks == 4


def test_backtest_uses_from_alias() -> None:
    data = {
        "from": "2021-01-01",
        "to": "2025-12-31",
        "cagr_pct": 14.2,
        "nifty_cagr_pct": 12.1,
        "sharpe": 1.1,
        "nifty_sharpe": 0.9,
        "max_drawdown_pct": -18.0,
        "worst_month_pct": -7.5,
        "equity": [],
        "drawdown": [],
        "caveat": {"en": "past", "hi": "अतीत"},
    }
    bt = Backtest.model_validate(data)
    assert bt.from_ == "2021-01-01"
    assert bt.model_dump(by_alias=True)["from"] == "2021-01-01"
    assert bt.label == "Backtest"
