"""app/api/prices.py: GET /prices/{ticker} status codes and error shape, with yfinance mocked."""

from __future__ import annotations

import logging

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


def test_prices_fetch_error_is_502_without_internal_detail(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(_ticker: str, _period: str) -> list[Close]:
        raise ConnectionError("proxy 10.0.0.7:3128 refused")

    monkeypatch.setattr(prices_route, "recent_closes", fail)
    with caplog.at_level(logging.WARNING, logger=prices_route.__name__):
        res = client.get("/prices/HDFCBANK.NS")
    assert res.status_code == 502
    assert res.json() == {"detail": "Prices are not available right now.", "code": "price_fetch_failed"}
    # the cause stays in the server log, not the response
    [record] = caplog.records
    assert "HDFCBANK.NS" in record.getMessage()
    assert record.exc_info is not None
    assert isinstance(record.exc_info[1], ConnectionError)
