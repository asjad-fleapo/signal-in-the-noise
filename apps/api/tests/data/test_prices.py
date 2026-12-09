"""app/data/prices.py: shaping yfinance history into [{date, close}]."""

from __future__ import annotations

import pandas as pd
import pytest

from app.data import prices


class FakeTicker:
    """yf.Ticker stand-in that records how history() was called."""

    calls: list[dict[str, object]] = []

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    def history(self, **kwargs: object) -> pd.DataFrame:
        FakeTicker.calls.append({"symbol": self.symbol, **kwargs})
        return pd.DataFrame({"Close": [100.123, 101.456]}, index=pd.to_datetime(["2026-12-08", "2026-12-09"]))


def test_recent_closes_shapes_and_rounds(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeTicker.calls = []
    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    assert prices.recent_closes("HDFCBANK.NS", "5d") == [
        {"date": "2026-12-08", "close": 100.12},
        {"date": "2026-12-09", "close": 101.46},
    ]
    assert FakeTicker.calls == [{"symbol": "HDFCBANK.NS", "period": "5d", "interval": "1d", "auto_adjust": True}]


def test_recent_closes_empty_history(monkeypatch: pytest.MonkeyPatch) -> None:
    class Empty(FakeTicker):
        def history(self, **_kwargs: object) -> pd.DataFrame:
            return pd.DataFrame({"Close": []})

    monkeypatch.setattr("yfinance.Ticker", Empty)
    assert prices.recent_closes("NOPE") == []
