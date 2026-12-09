"""app/api/prices.py: GET /prices/{ticker} status codes and error shape, with yfinance mocked."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import prices as prices_route
from app.data.prices import Close


def test_prices_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    closes: list[Close] = [{"date": "2026-12-08", "close": 100.0}, {"date": "2026-12-09", "close": 101.5}]
    seen: list[tuple[str, str]] = []

    def fake(ticker: str, period: str) -> list[Close]:
        seen.append((ticker, period))
        return closes

    monkeypatch.setattr(prices_route, "recent_closes", fake)
    res = client.get("/prices/HDFCBANK.NS", params={"period": "5d"})
    assert res.status_code == 200
    assert res.json() == {"ticker": "HDFCBANK.NS", "period": "5d", "closes": closes}
    assert seen == [("HDFCBANK.NS", "5d")]


def test_prices_default_period_is_one_month(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prices_route, "recent_closes", lambda _t, period: [{"date": period, "close": 1.0}])
    assert client.get("/prices/TCS.NS").json()["period"] == "1mo"


def test_prices_empty_is_404(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prices_route, "recent_closes", lambda _t, _p: [])
    res = client.get("/prices/NOPE")
    assert res.status_code == 404
    assert res.json() == {"detail": "No price data for NOPE", "code": "no_price_data"}


def test_prices_fetch_error_is_502(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_ticker: str, _period: str) -> list[Close]:
        raise ConnectionError("offline")

    monkeypatch.setattr(prices_route, "recent_closes", fail)
    res = client.get("/prices/HDFCBANK.NS")
    assert res.status_code == 502
    assert res.json()["code"] == "price_fetch_failed"
    assert "offline" in res.json()["detail"]
