"""app/data/market.py: turning yfinance history into the index strip, with symbol fallback."""

from __future__ import annotations

import math

import pandas as pd
import pytest

import app.data.market as dm


class FakeTicker:
    """yf.Ticker stand-in: closes per symbol; a symbol missing from the map raises."""

    closes: dict[str, list[float]] = {}

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    def history(self, **_kwargs: object) -> pd.DataFrame:
        if self.symbol not in self.closes:
            raise ConnectionError(f"no route to {self.symbol}")
        return pd.DataFrame({"Close": self.closes[self.symbol]})


@pytest.fixture
def fake_yf(monkeypatch: pytest.MonkeyPatch) -> type[FakeTicker]:
    FakeTicker.closes = {}
    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    return FakeTicker


def test_change_pct() -> None:
    assert dm.change_pct(101.0, 100.0) == 1.0
    assert dm.change_pct(99.5, 100.0) == -0.5
    assert dm.change_pct(100.0, None) is None


def test_last_two_closes_skips_nan(fake_yf: type[FakeTicker]) -> None:
    fake_yf.closes = {"^NSEI": [100.0, math.nan, 102.0]}
    assert dm._last_two_closes("^NSEI") == (102.0, 100.0)


def test_last_two_closes_single_bar(fake_yf: type[FakeTicker]) -> None:
    fake_yf.closes = {"^NSEI": [100.0]}
    assert dm._last_two_closes("^NSEI") == (100.0, None)


def test_last_two_closes_empty(fake_yf: type[FakeTicker]) -> None:
    fake_yf.closes = {"^NSEI": []}
    assert dm._last_two_closes("^NSEI") is None


def test_fetch_indices_full_strip(fake_yf: type[FakeTicker]) -> None:
    fake_yf.closes = {sym: [100.0, 101.234] for _, _, syms in dm.STRIP for sym in syms}
    out = dm.fetch_indices()
    assert [q["key"] for q in out] == [key for key, _, _ in dm.STRIP]
    assert out[0] == {"key": "NIFTY50", "label": "NIFTY 50", "value": 101.23, "change_pct": 1.23}


def test_fetch_indices_falls_back_to_second_symbol(fake_yf: type[FakeTicker]) -> None:
    fake_yf.closes = {"USDINR=X": [84.0, 84.42]}  # "INR=X" raises, the fallback answers
    out = dm.fetch_indices()
    assert [q["key"] for q in out] == ["USDINR"]
    assert out[0]["value"] == 84.42


def test_fetch_indices_skips_missing_and_raises_when_all_fail(fake_yf: type[FakeTicker]) -> None:
    with pytest.raises(RuntimeError, match="no index data"):
        dm.fetch_indices()
