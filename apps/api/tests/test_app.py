"""main.py: /health, /prices, the disclaimer header, CORS and the contract error shape."""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import main
from errors import ApiError
from main import DEFAULT_CORS_ORIGINS, DISCLAIMER, parse_cors_origins


def test_health(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["paper_only"] is True
    assert body["llm"]["provider"] == "anthropic"
    assert body["llm"]["api_key_set"] is True
    assert "test-key" not in res.text  # the key itself never leaves the server


def test_disclaimer_header_on_every_response(client: TestClient) -> None:
    assert client.get("/health").headers["X-Disclaimer"] == DISCLAIMER
    assert client.get("/nope").headers["X-Disclaimer"] == DISCLAIMER


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, [DEFAULT_CORS_ORIGINS]),
        ("", []),
        ("https://a.example", ["https://a.example"]),
        (" https://a.example , ,http://b.example ", ["https://a.example", "http://b.example"]),
    ],
)
def test_parse_cors_origins(raw: str | None, expected: list[str]) -> None:
    assert parse_cors_origins(raw) == expected


def test_cors_allows_dev_origin(client: TestClient) -> None:
    res = client.get("/health", headers={"Origin": DEFAULT_CORS_ORIGINS})
    assert res.headers["access-control-allow-origin"] == DEFAULT_CORS_ORIGINS
    assert "X-Disclaimer" in res.headers["access-control-expose-headers"]


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    res = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in res.headers


def test_api_error_shape(client: TestClient) -> None:
    @main.app.get("/_test/error")
    def boom() -> None:
        raise ApiError(418, "teapot", "I am a teapot.")

    try:
        res = client.get("/_test/error")
    finally:
        main.app.router.routes.pop()
    assert res.status_code == 418
    assert res.json() == {"detail": "I am a teapot.", "code": "teapot"}


def test_prices_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    closes = [{"date": "2026-12-08", "close": 100.0}, {"date": "2026-12-09", "close": 101.5}]
    monkeypatch.setattr(main, "recent_closes", lambda ticker, period: closes)
    res = client.get("/prices/HDFCBANK.NS", params={"period": "5d"})
    assert res.status_code == 200
    assert res.json() == {"ticker": "HDFCBANK.NS", "period": "5d", "closes": closes}


def test_prices_empty_is_404(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "recent_closes", lambda ticker, period: [])
    res = client.get("/prices/NOPE")
    assert res.status_code == 404
    assert res.json()["code"] == "no_price_data"


def test_prices_fetch_error_is_502(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(ticker: str, period: str) -> list[dict[str, object]]:
        raise ConnectionError("offline")

    monkeypatch.setattr(main, "recent_closes", fail)
    res = client.get("/prices/HDFCBANK.NS")
    assert res.status_code == 502
    assert res.json()["code"] == "price_fetch_failed"
    assert "offline" in res.json()["detail"]


def test_recent_closes_shapes_yfinance_history(monkeypatch: pytest.MonkeyPatch) -> None:
    import data.prices as prices

    history = pd.DataFrame({"Close": [100.123, 101.456]}, index=pd.to_datetime(["2026-12-08", "2026-12-09"]))

    class FakeTicker:
        def __init__(self, symbol: str) -> None:
            self.symbol = symbol

        def history(self, **_kwargs: object) -> pd.DataFrame:
            return history

    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    assert prices.recent_closes("HDFCBANK.NS") == [
        {"date": "2026-12-08", "close": 100.12},
        {"date": "2026-12-09", "close": 101.46},
    ]
