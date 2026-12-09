"""app/services/market.py with the data source mocked: fresh fetch, cache, TTLs, stale fallback, total failure."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.data.market import IndexQuote
from app.data.universe import IST
from app.services import market as market_service
from app.services.market import get_market_strip
from app.store.db import kv_get, kv_set

NOW = datetime(2026, 12, 9, 11, 0, tzinfo=IST)  # a Wednesday, market open

QUOTES: list[IndexQuote] = [
    {"key": "NIFTY50", "label": "NIFTY 50", "value": 26142.35, "change_pct": 0.42},
    {"key": "INDIAVIX", "label": "INDIA VIX", "value": 12.1, "change_pct": -1.0},
]


class FetchSpy:
    """Stands in for app.data.market.fetch_indices; counts calls, can be told to fail."""

    def __init__(self, quotes: list[IndexQuote] = QUOTES, fail: bool = False) -> None:
        self.quotes = quotes
        self.fail = fail
        self.calls = 0

    def __call__(self) -> list[IndexQuote]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("no index data returned")
        return self.quotes


class Clock:
    """A settable monotonic() so TTLs can be crossed without sleeping."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    c = Clock()
    monkeypatch.setattr(market_service, "monotonic", c)
    return c


@pytest.fixture
def market_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_service, "is_market_open", lambda: True)
    monkeypatch.setattr(market_service, "now_ist", lambda: NOW)


@pytest.fixture
def market_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_service, "is_market_open", lambda: False)
    monkeypatch.setattr(market_service, "now_ist", lambda: NOW.replace(hour=20))


def _use_fetch(monkeypatch: pytest.MonkeyPatch, spy: FetchSpy) -> FetchSpy:
    monkeypatch.setattr(market_service, "fetch_indices", spy)
    return spy


@pytest.mark.usefixtures("market_open")
def test_fresh_fetch_in_market_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    strip = get_market_strip()
    assert spy.calls == 1
    assert strip.market_open is True
    assert strip.delayed_minutes == market_service.DELAY_MINUTES
    assert strip.stale is False
    assert strip.as_of == "2026-12-09T11:00:00+05:30"
    assert [i.key for i in strip.indices] == ["NIFTY50", "INDIAVIX"]
    assert strip.mood.key == "calm"


@pytest.mark.usefixtures("market_open")
def test_fresh_fetch_saves_last_good(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    saved = kv_get(market_service.KV_KEY)
    assert saved is not None
    assert json.loads(saved) == {"indices": QUOTES, "fetched_at": NOW.isoformat(timespec="seconds")}


@pytest.mark.usefixtures("market_open")
def test_second_call_within_ttl_uses_cache(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    first = get_market_strip()
    clock.now += market_service.TTL_OPEN_S - 1
    second = get_market_strip()
    assert spy.calls == 1
    assert first == second


@pytest.mark.usefixtures("market_open")
def test_refetches_after_open_ttl(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    clock.now += market_service.TTL_OPEN_S + 1
    get_market_strip()
    assert spy.calls == 2


@pytest.mark.usefixtures("market_closed")
def test_closed_market_caches_for_longer(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    clock.now += market_service.TTL_OPEN_S + 1  # past the open-market TTL, still inside the closed one
    get_market_strip()
    assert spy.calls == 1
    clock.now += market_service.TTL_CLOSED_S
    get_market_strip()
    assert spy.calls == 2


@pytest.mark.usefixtures("market_closed")
def test_closed_market_shows_last_close(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    strip = get_market_strip()
    assert strip.market_open is False
    assert strip.delayed_minutes == 0
    assert strip.stale is False
    assert strip.as_of == "2026-12-09T15:30:00+05:30"


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_falls_back_to_memory_cache_marked_stale(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    clock.now += market_service.TTL_OPEN_S + 1
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    strip = get_market_strip()
    assert strip.stale is True
    assert strip.indices[0].value == QUOTES[0]["value"]


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_does_not_overwrite_last_good(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> None:
    _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    saved = kv_get(market_service.KV_KEY)
    clock.now += market_service.TTL_OPEN_S + 1
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    get_market_strip()
    assert kv_get(market_service.KV_KEY) == saved


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_after_restart_uses_kv_last_good(monkeypatch: pytest.MonkeyPatch) -> None:
    kv_set(market_service.KV_KEY, json.dumps({"indices": QUOTES, "fetched_at": NOW.isoformat()}))
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    strip = get_market_strip()
    assert strip.stale is True
    assert strip.indices[0].key == "NIFTY50"


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_retries_on_next_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failure is not cached: the next request tries the source again."""
    kv_set(market_service.KV_KEY, json.dumps({"indices": QUOTES, "fetched_at": NOW.isoformat()}))
    spy = _use_fetch(monkeypatch, FetchSpy(fail=True))
    get_market_strip()
    get_market_strip()
    assert spy.calls == 2


@pytest.mark.usefixtures("market_open")
def test_failed_fetch_with_nothing_saved_raises_502(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_fetch(monkeypatch, FetchSpy(fail=True))
    with pytest.raises(ApiError) as err:
        get_market_strip()
    assert (err.value.status, err.value.code) == (502, "price_fetch_failed")


@pytest.mark.usefixtures("market_open")
def test_reset_cache_forgets_memory_but_not_kv(monkeypatch: pytest.MonkeyPatch) -> None:
    spy = _use_fetch(monkeypatch, FetchSpy())
    get_market_strip()
    market_service.reset_cache()
    get_market_strip()
    assert spy.calls == 2
    assert kv_get(market_service.KV_KEY) is not None


@pytest.mark.usefixtures("market_open")
def test_old_snapshot_in_market_hours_is_stale() -> None:
    old = (NOW - timedelta(seconds=market_service.STALE_AFTER_S + 60)).isoformat()
    strip = market_service._build({"indices": QUOTES, "fetched_at": old}, open_now=True)
    assert strip.stale is True


@pytest.mark.usefixtures("market_open")
def test_recent_snapshot_in_market_hours_is_fresh() -> None:
    recent = (NOW - timedelta(seconds=market_service.STALE_AFTER_S - 60)).isoformat()
    strip = market_service._build({"indices": QUOTES, "fetched_at": recent}, open_now=True)
    assert strip.stale is False


@pytest.mark.usefixtures("market_closed")
def test_old_snapshot_outside_market_hours_is_not_stale() -> None:
    old = (NOW - timedelta(days=1)).isoformat()
    strip = market_service._build({"indices": QUOTES, "fetched_at": old}, open_now=False)
    assert strip.stale is False


@pytest.mark.usefixtures("market_open")
def test_build_without_vix_uses_nifty_only() -> None:
    quotes: list[IndexQuote] = [{"key": "NIFTY50", "label": "NIFTY 50", "value": 1.0, "change_pct": 2.0}]
    strip = market_service._build({"indices": quotes, "fetched_at": NOW.isoformat()}, open_now=True)
    assert strip.mood.key == "jumpy"


@pytest.mark.usefixtures("market_open")
def test_build_uses_vix_level_for_mood() -> None:
    quotes: list[IndexQuote] = [{"key": "INDIAVIX", "label": "INDIA VIX", "value": 25.0, "change_pct": None}]
    strip = market_service._build({"indices": quotes, "fetched_at": NOW.isoformat()}, open_now=True)
    assert strip.mood.key == "jumpy"
