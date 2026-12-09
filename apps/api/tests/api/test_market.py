"""app/api/market.py: GET /api/market over HTTP (the cache and fallback rules are in tests/services)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import market as market_route
from app.core.errors import ApiError
from app.domain.models import MarketStrip, Mood
from app.main import DISCLAIMER

STRIP = MarketStrip(
    as_of="2026-12-09T15:30:00+05:30",
    market_open=False,
    delayed_minutes=0,
    stale=False,
    indices=[],
    mood=Mood(key="calm", text={"en": "calm", "hi": "शांत"}),
)


def test_market_returns_the_strip(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_route, "get_market_strip", lambda: STRIP)
    res = client.get("/api/market")
    assert res.status_code == 200
    assert res.json() == STRIP.model_dump()
    assert res.headers["X-Disclaimer"] == DISCLAIMER


def test_market_failure_uses_contract_error(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def down() -> MarketStrip:
        raise ApiError(502, "price_fetch_failed", "Prices are not available right now.")

    monkeypatch.setattr(market_route, "get_market_strip", down)
    res = client.get("/api/market")
    assert res.status_code == 502
    assert res.json() == {"detail": "Prices are not available right now.", "code": "price_fetch_failed"}


def test_market_end_to_end_with_data_source_mocked(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Route → service → mood → store, with only the yfinance adapter replaced."""
    from app.services import market as market_service

    monkeypatch.setattr(
        market_service,
        "fetch_indices",
        lambda: [{"key": "NIFTY50", "label": "NIFTY 50", "value": 26142.35, "change_pct": 0.42}],
    )
    body = client.get("/api/market").json()
    assert body["indices"] == [{"key": "NIFTY50", "label": "NIFTY 50", "value": 26142.35, "change_pct": 0.42}]
    assert body["mood"]["key"] == "calm"
    assert MarketStrip.model_validate(body)
