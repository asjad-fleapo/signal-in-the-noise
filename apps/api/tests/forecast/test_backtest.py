"""scripts/backtest.py: features, scoring, slope fit, portfolio simulation and the JSON it writes.

Synthetic, deterministic prices only: no network, and the LLM mode runs against `fake_llm`.
"""

from __future__ import annotations

import json
import math
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.data.universe import IST
from app.domain.models import Backtest, Calibration
from app.forecast.brier import Bucket
from app.forecast.calibrate import K_DEFAULT
from app.llm import LLMUnavailable
from app.llm.client import model_for
from scripts import backtest as bt
from tests.fakes import FakeProvider, Raise

TICKERS = ("HDFCBANK", "ICICIBANK", "TCS", "INFY", "RELIANCE")
NOW = datetime(2026, 12, 9, 20, 0, tzinfo=IST)


def _weekdays(start: date, end: date) -> list[date]:
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def synthetic_closes(crash: bool = False) -> bt.Closes:
    """NIFTY and five stocks from mid-2022 to Dec 2026, each a drift plus a slow wave (so momentum varies)."""
    days = _weekdays(date(2022, 6, 1), date(2026, 12, 8))
    closes: bt.Closes = {
        bt.NIFTY: [(d, 18000 * math.exp(0.0002 * t + 0.03 * math.sin(t / 45))) for t, d in enumerate(days)]
    }
    for k, ticker in enumerate(TICKERS):
        series = []
        for t, d in enumerate(days):
            px = 1000 * math.exp((0.0001 * k) * t + 0.08 * math.sin(t / (20 + 7 * k) + k))
            if crash and t > len(days) // 2:
                px *= 0.6  # a sudden 40% fall in every stock
            series.append((d, px))
        closes[f"{ticker}.NS"] = series
    return closes


@pytest.fixture
def prices() -> bt.Prices:
    return bt.Prices.from_closes(synthetic_closes())


def _features(rel20: float = 0.0, **over: object) -> bt.Features:
    base = {
        "ticker": "HDFCBANK",
        "sector": "Banking",
        "ret": {5: 1.0, 20: 2.0 + rel20, 60: 3.0},
        "nifty_ret": {5: 0.5, 20: 2.0, 60: 4.0},
        "vol20": 18.0,
        "pos52": 70.0,
        "sector20": 1.5,
    }
    base.update(over)
    return bt.Features(**base)  # type: ignore[arg-type]


# ---- slope fit ---------------------------------------------------------------------------------

DESIGN = [  # forecast-and-calibration.md §2: the design buckets
    (40, 45, 42.5, 44, 168), (45, 50, 47.5, 46, 301), (50, 55, 52.5, 51, 356), (55, 60, 57.5, 55, 287),
    (60, 65, 62.5, 58, 212), (65, 70, 67.5, 61, 104), (70, None, 72.5, 63, 52),
]  # fmt: skip


def test_fit_on_the_design_buckets_gives_the_documented_slopes() -> None:
    buckets = [Bucket(lo, hi, mid, happened, n, hidden=False) for lo, hi, mid, happened, n in DESIGN]
    assert bt.fit_slopes(buckets) == (0.62, 0.93)


def test_fit_is_bounded_and_defaults_an_empty_side() -> None:
    too_sure = [Bucket(60, 65, 62.5, 50.0, 100, hidden=False)]  # said 62.5, happened 50 → k = 0
    assert bt.fit_slopes(too_sure) == (0.4, K_DEFAULT)
    too_shy = [Bucket(40, 45, 42.5, 20.0, 100, hidden=False)]  # k = 4 → capped at 1
    assert bt.fit_slopes(too_shy) == (K_DEFAULT, 1.0)
    assert bt.fit_slopes([Bucket(50, 55, 50.0, 60.0, 10, hidden=False)]) == (K_DEFAULT, K_DEFAULT)


def test_shrunk_p_is_an_integer_in_range() -> None:
    assert bt.shrunk_p(69, 0.62, 0.93) == 62
    assert bt.shrunk_p(1, 1.0, 1.0) == 1
    assert bt.shrunk_p(100, 1.0, 1.0) == 99


def test_walk_forward_uses_the_default_until_twelve_dates() -> None:
    forecasts = [bt.Forecast(k, date(2024, 1, 2), k, "TCS", "IT", 60, 0) for k in range(15) for _ in range(5)]
    slopes = bt.walk_forward(forecasts)
    assert all(slopes[k] == (K_DEFAULT, K_DEFAULT) for k in range(12))
    assert slopes[12] == (0.4, K_DEFAULT)  # always 60, never happened: shrink as hard as allowed


# ---- features and scoring ----------------------------------------------------------------------


@pytest.mark.parametrize(("rel20", "p"), [(0.0, 50), (0.1, 52), (-0.26, 45), (3.0, 60), (-3.0, 40)])
def test_baseline_rule(rel20: float, p: int) -> None:
    assert bt.baseline_p(_features(rel20)) == p


def test_anonymised_card_names_no_company_or_date() -> None:
    card = bt.anonymised_card(_features(1.0))
    assert "Company A (Banking)" in card
    assert "HDFC" not in card
    assert "20" + "24" not in card
    assert "2026" not in card
    assert "day -20 to 0: +3.00% (NIFTY 50 +2.00%)" in card


def test_features_use_only_data_up_to_the_base_day(prices: bt.Prices) -> None:
    i = prices.index_before(date(2025, 3, 4))
    assert i is not None
    before = bt.features_at(prices, i, TICKERS)
    for series in prices.stocks.values():
        for k in range(i + 1, len(series)):
            series[k] = 1.0  # rewrite the future
    prices.nifty[i + 1 :] = [1.0] * (len(prices.nifty) - i - 1)
    assert bt.features_at(prices, i, TICKERS) == before
    f = before["TCS"]
    assert f.sector == "IT"
    assert 0 <= f.pos52 <= 100
    assert f.vol20 > 0
    assert f.rel20 == pytest.approx(f.ret[20] - f.nifty_ret[20])


def test_features_skip_stocks_without_enough_history(prices: bt.Prices) -> None:
    assert bt.features_at(prices, 10, TICKERS) == {}
    prices.stocks["TCS"][:300] = [None] * 300
    assert "TCS" not in bt.features_at(prices, 320, TICKERS)
    assert "UNKNOWN" not in bt.features_at(prices, 320, ["UNKNOWN"])


def test_flat_stock_sits_mid_range() -> None:
    closes = synthetic_closes()
    closes["TCS.NS"] = [(d, 100.0) for d, _ in closes["TCS.NS"]]
    prices = bt.Prices.from_closes(closes)
    f = bt.features_at(prices, 400, ["TCS"])["TCS"]
    assert f.pos52 == 50.0
    assert f.vol20 == 0.0


def test_outcome_is_strict_and_needs_both_bars(prices: bt.Prices) -> None:
    base = 300
    end = prices.index_on_or_after(prices.days[base] + timedelta(days=28))
    assert end is not None
    ratio = prices.nifty[end] / prices.nifty[base]
    prices.stocks["TCS"][base], prices.stocks["TCS"][end] = 100.0, 100.0 * ratio  # an exact tie
    assert bt.outcome_at(prices, "TCS", base) == 0
    prices.stocks["TCS"][end] = 100.0 * ratio * 1.001
    assert bt.outcome_at(prices, "TCS", base) == 1
    assert bt.outcome_at(prices, "TCS", len(prices.days) - 2) is None  # resolution not out yet
    prices.stocks["TCS"][base] = None
    assert bt.outcome_at(prices, "TCS", base) is None
    assert bt.outcome_at(prices, "NOPE", base) is None


def test_prices_align_to_the_nifty_calendar() -> None:
    d1, d2, d3 = date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)
    prices = bt.Prices.from_closes({bt.NIFTY: [(d1, 1.0), (d2, 2.0), (d3, 3.0)], "TCS.NS": [(d2, 10.0)]})
    assert prices.stocks["TCS"] == [None, 10.0, 10.0]  # carried forward, never backward
    assert prices.index_before(d1) is None
    assert prices.index_before(d3) == 1
    assert prices.index_on_or_after(date(2024, 1, 4)) is None
    with pytest.raises(ValueError, match="NIFTY"):
        bt.Prices.from_closes({"TCS.NS": [(d1, 1.0)]})


def test_forecast_dates() -> None:
    dates = bt.forecast_dates()
    assert (len(dates), dates[0], dates[-1]) == (37, date(2024, 1, 2), date(2026, 10, 6))


# ---- portfolio rules ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("p", "w"), [(51, 0.0), (52, 2.3), (54, 3.0), (58, 4.5), (62, 6.0), (70, 9.0), (73, 10.0), (90, 10.0)]
)
def test_size_table(p: int, w: float) -> None:
    assert bt.size(p) == w


def test_target_book_applies_sector_cash_and_count_limits() -> None:
    banks = {f"B{i}": 75 for i in range(5)}  # 10% each, Banking capped at 30%
    others = {f"O{i}": 60 + i % 5 for i in range(30)}
    sectors = dict.fromkeys(banks, "Banking") | {t: f"S{i}" for i, t in enumerate(others)}
    book = bt.target_book(banks | others, sectors)
    assert sum(w for t, w in book.items() if sectors[t] == "Banking") == 30.0
    assert sum(book.values()) <= 90.0 + 1e-9
    assert len(book) <= bt.MAX_HOLDINGS
    assert all(w >= bt.MIN_TRADE for w in book.values())
    assert bt.target_book({"X": 51}, {"X": "IT"}) == {}


def test_rebalance_sells_first_never_overspends_and_respects_the_stop() -> None:
    px = {"A": 100.0, "B": 50.0}
    book = bt.Book(cash=1000.0, qty={"A": 90})  # A is 90% of the book
    bt.rebalance(book, {"B": 9.0}, px, stop_active=False)
    assert "A" not in book.qty
    assert book.qty["B"] == 18
    assert book.cash >= 0
    assert book.trades == 2
    assert book.costs > 0
    stopped = bt.Book(cash=10_000.0)
    bt.rebalance(stopped, {"A": 10.0}, px, stop_active=True)
    assert stopped.qty == {}
    assert stopped.trades == 0
    poor = bt.Book(cash=1000.0, qty={"A": 90})
    bt.rebalance(poor, {"A": 90.0, "B": 9.0}, px, stop_active=False)
    assert poor.cash >= 0


def test_trade_to_the_same_quantity_is_a_no_op() -> None:
    book = bt.Book(qty={"A": 5})
    book.trade_to("A", 5, 10.0)
    assert book.trades == 0


def test_simulation_triggers_the_drawdown_stop_in_a_crash() -> None:
    prices = bt.Prices.from_closes(synthetic_closes(crash=True))
    forecasts = [
        bt.Forecast(k, d, b, t, "IT", 70, 1)
        for k, d in enumerate(bt.forecast_dates())
        if (b := prices.index_before(d)) is not None
        for t in TICKERS
    ]
    slopes = dict.fromkeys(range(37), (1.0, 1.0))
    equity, stats = bt.simulate(prices, forecasts, slopes)
    assert stats["drawdown_stops"] >= 1
    worst = min(bt.drawdowns([row["value"] for row in equity]))
    assert worst > -40  # halving at -8% kept the book far above the 40% fall


# ---- metrics -----------------------------------------------------------------------------------


def test_metrics() -> None:
    assert bt.drawdowns([100, 110, 99, 121]) == [0.0, 0.0, -10.0, 0.0]
    assert bt.cagr([100, 121], date(2024, 1, 1), date(2026, 1, 1)) == pytest.approx(10.0, abs=0.1)
    assert bt.sharpe([100.0] * 30) == 0.0
    with pytest.raises(ValueError, match="20 daily returns"):
        bt.sharpe([100.0] * 5)
    rising = [100 * 1.001**k for k in range(60)]
    assert bt.sharpe(rising) > 0
    rows = [
        {"date": "2024-01-02", "value": 100.0}, {"date": "2024-01-31", "value": 90.0},
        {"date": "2024-02-29", "value": 99.0}, {"date": "2024-03-29", "value": 95.0},
    ]  # fmt: skip
    assert bt.worst_month(rows) == -10.0


# ---- end to end --------------------------------------------------------------------------------


def _run(tmp_path: Path, *argv: str) -> dict[str, object]:
    out = tmp_path / "backtest.json"
    bt.main([*argv, "--out", str(out)], closes=synthetic_closes(), now=NOW)
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_baseline_run_writes_a_valid_labelled_file(tmp_path: Path) -> None:
    data = _run(tmp_path, "--baseline")
    assert (data["mode"], data["model"], data["generated_at"]) == ("baseline", None, "2026-12-09T20:00:00+05:30")
    assert "git_sha" in data
    cal = Calibration.model_validate(data["calibration"])
    port = Backtest.model_validate(data["backtest"])
    assert cal.label == port.label == "Backtest"
    assert cal.n == 37 * len(TICKERS)
    assert sum(b.n for b in cal.buckets) == cal.n
    assert cal.from_ == "2024-01-02"
    assert cal.to == "2026-10-06"
    assert set(cal.caveat) == {"en", "hi"}
    assert "no-AI baseline" in cal.readout["en"]
    assert data["shrink"] == {"k_hi": 0.6, "k_lo": 0.6}  # baseline slopes never steer the live Judge
    assert bt.START_VALUE * 0.999 <= port.equity[0].value <= bt.START_VALUE
    assert len(port.equity) == len(port.drawdown)
    assert data == _run(tmp_path, "--baseline")  # deterministic


def test_llm_mode_calls_the_judge_once_per_card(tmp_path: Path, fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", *[bt.JudgeChance(p_raw=64) for _ in range(400)])
    data = _run(tmp_path)
    calls = fake_llm.calls_for("judge")
    assert 0 < len(calls) <= 37 * len(TICKERS)
    assert {c.system for c in calls} == {bt.JUDGE_SYSTEM}  # one stable, cacheable prefix
    assert not any(t in m.content for c in calls for m in c.messages for t in TICKERS)
    assert (data["mode"], data["model"]) == ("llm", model_for("cheap"))
    cal = Calibration.model_validate(data["calibration"])
    assert [b.lo for b in cal.buckets] == [60]
    assert data["shrink"] == data["shrink_fitted"]
    assert "no-AI" not in cal.readout["en"]


def test_llm_mode_without_a_model_exits_with_a_hint(tmp_path: Path, fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", *[Raise(LLMUnavailable()) for _ in range(400)])
    with pytest.raises(SystemExit) as caught:
        _run(tmp_path)
    assert caught.value.code == 2


def test_no_scorable_forecast_is_an_error() -> None:
    with pytest.raises(ValueError, match="no forecast"):
        bt.calibration_section([], "baseline")


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        bt.parse_args(["--help"])
    assert caught.value.code == 0
    assert "--baseline" in capsys.readouterr().out


def test_closes_cache_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_download(symbols: list[str], period: str) -> dict[str, list[dict[str, object]]]:
        calls.append(symbols)
        return {s: [{"date": "2024-01-01", "close": 1.5}] for s in symbols}

    monkeypatch.setattr(bt, "download_history", fake_download)
    cache = tmp_path / "sub" / "closes.json"
    first = bt.load_closes(cache, ["TCS"])
    assert first == {bt.NIFTY: [(date(2024, 1, 1), 1.5)], "TCS.NS": [(date(2024, 1, 1), 1.5)]}
    assert bt.load_closes(cache, ["TCS"]) == first
    assert len(calls) == 1  # the second read came from the cache
    assert bt.load_closes(None, ["TCS"]) == first
    assert len(calls) == 2


def test_git_sha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    assert bt.git_sha() is None
