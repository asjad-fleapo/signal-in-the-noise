"""GET /api/market with yfinance mocked: fresh fetch, cache hit, stale fallback, total failure."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from data.market import IndexQuote
from data.universe import IST
from routers import market as market_router
from store.db import kv_get, kv_set

NOW = datetime(2026, 12, 9, 11, 0, tzinfo=IST)  # a Wednesday, market open

QUOTES: list[IndexQuote] = [
    {"key": "NIFTY50", "label": "NIFTY 50", "value": 26142.35, "change_pct": 0.42},
    {"key": "INDIAVIX", "label": "INDIA VIX", "value": 12.1, "change_pct": -1.0},
]


class FetchSpy:
    """Stands in for data.market.fetch_indices; counts calls, can be told to fail."""

    def __init__(self, quotes: list[IndexQuote] = QUOTES, fail: bool = False) -> None:
        self.quotes = quotes
        self.fail = fail
        self.calls = 0

    def __call__(self) -> list[IndexQuote]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("no index data returned")
        return self.quotes


@pytest.fixture
def market_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_router, "is_market_open", lambda: True)
    monkeypatch.setattr(market_router, "now_ist", lambda: NOW)


@pytest.fixture
def market_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_router, "is_market_open", lambda: False)
    monkeypatch.setattr(market_router, "now_ist", lambda: NOW.replace(hour=20))


def _use_fetch(monkeypatch: pytest.MonkeyPatch, spy: FetchSpy) -> FetchSpy:
    monkeypatch.setattr(market_router, "fetch_indices", spy)
    return spy


@pytest.mark.usefixtures("market_open")
def test_fresh_fetch_in_market_hours(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    res = client.get("/api/market")
    assert res.status_code == 200
    body = res.json()
    assert spy.calls == 1
    assert body["market_open"] is True
    assert body["delayed_minutes"] == market_router.DELAY_MINUTES
    assert body["stale"] is False
    assert body["as_of"] == "2026-12-09T11:00:00+05:30"
    assert [i["key"] for i in body["indices"]] == ["NIFTY50", "INDIAVIX"]
    assert body["mood"]["key"] == "calm"
    assert set(body["mood"]["text"]) == {"en", "hi"}


@pytest.mark.usefixtures("market_open")
def test_fresh_fetch_saves_last_good(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    client.get("/api/market")
    saved = kv_get(market_router.KV_KEY)
    assert saved is not None
    assert json.loads(saved)["indices"] == QUOTES


@pytest.mark.usefixtures("market_open")
def test_second_call_within_ttl_uses_cache(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    first = client.get("/api/market").json()
    second = client.get("/api/market").json()
    assert spy.calls == 1
    assert first == second


@pytest.mark.usefixtures("market_open")
def test_refetches_after_ttl(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    clock = [1000.0]
    monkeypatch.setattr(market_router, "monotonic", lambda: clock[0])
    client.get("/api/market")
    clock[0] += market_router.TTL_OPEN_S + 1
    client.get("/api/market")
    assert spy.calls == 2


@pytest.mark.usefixtures("market_closed")
def test_closed_market_shows_last_close(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    body = client.get("/api/market").json()
    assert body["market_open"] is False
    assert body["delayed_minutes"] == 0
    assert body["stale"] is False
    assert body["as_of"] == "2026-12-09T15:30:00+05:30"


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_falls_back_to_memory_cache_marked_stale(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(market_router, "monotonic", lambda: clock[0])
    _use_fetch(monkeypatch, FetchSpy())
    client.get("/api/market")
    clock[0] += market_router.TTL_OPEN_S + 1
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    res = client.get("/api/market")
    assert res.status_code == 200
    assert res.json()["stale"] is True
    assert res.json()["indices"][0]["value"] == QUOTES[0]["value"]


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_after_restart_uses_kv_last_good(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    kv_set(market_router.KV_KEY, json.dumps({"indices": QUOTES, "fetched_at": NOW.isoformat()}))
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    res = client.get("/api/market")
    assert res.status_code == 200
    assert res.json()["stale"] is True
    assert res.json()["indices"][0]["key"] == "NIFTY50"


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_with_nothing_saved_is_502(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    res = client.get("/api/market")
    assert res.status_code == 502
    assert res.json() == {"detail": "Prices are not available right now.", "code": "price_fetch_failed"}


@pytest.mark.usefixtures("market_open")
def test_old_snapshot_in_market_hours_is_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    old = (NOW - timedelta(seconds=market_router.STALE_AFTER_S + 60)).isoformat()
    strip = market_router._build({"indices": QUOTES, "fetched_at": old}, open_now=True)
    assert strip.stale is True


@pytest.mark.usefixtures("market_open")
def test_build_without_vix_uses_nifty_only() -> None:
    quotes: list[IndexQuote] = [{"key": "NIFTY50", "label": "NIFTY 50", "value": 1.0, "change_pct": 2.0}]
    strip = market_router._build({"indices": quotes, "fetched_at": NOW.isoformat()}, open_now=True)
    assert strip.mood.key == "jumpy"
