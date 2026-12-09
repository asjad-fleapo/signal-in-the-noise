"""The market strip behind GET /api/market: fetch, cache, and fall back to the last good snapshot.

Cache: 60 s in market hours, 15 min otherwise. The last good value is also kept
in the kv table, so after a restart or a failed fetch we return it with
stale=true instead of a 5xx.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from time import monotonic
from typing import TypedDict

from app.core.errors import ApiError
from app.data.market import IndexQuote, fetch_indices
from app.data.universe import IST, is_market_open, last_close, now_ist
from app.domain.models import IndexTick, MarketStrip
from app.explain.mood import mood
from app.store.db import kv_get, kv_set

DELAY_MINUTES = 15  # yfinance index quotes lag the exchange by about this much
STALE_AFTER_S = 30 * 60  # in market hours, data older than this is flagged "old prices"
TTL_OPEN_S = 60
TTL_CLOSED_S = 15 * 60
KV_KEY = "market.last_good"


class Snapshot(TypedDict):
    indices: list[IndexQuote]
    fetched_at: str  # ISO 8601, IST


class _Cache(TypedDict):
    at: float  # monotonic() of the last successful fetch
    value: Snapshot | None


_lock = threading.Lock()
_cache: _Cache = {"at": 0.0, "value": None}


def reset_cache() -> None:
    """Forget the in-memory snapshot (the kv copy stays). Used by tests."""
    with _lock:
        _cache["at"], _cache["value"] = 0.0, None


def _ttl(open_now: bool) -> int:
    return TTL_OPEN_S if open_now else TTL_CLOSED_S


def _load_last_good() -> Snapshot | None:
    raw = kv_get(KV_KEY)
    return json.loads(raw) if raw else None


def _build(snapshot: Snapshot, open_now: bool) -> MarketStrip:
    fetched_at = datetime.fromisoformat(snapshot["fetched_at"])
    now = now_ist()
    # Outside market hours the numbers are the last close and never stale.
    stale = open_now and (now - fetched_at).total_seconds() > STALE_AFTER_S
    as_of = fetched_at if open_now else last_close(now)
    by_key = {i["key"]: i for i in snapshot["indices"]}
    vix = by_key.get("INDIAVIX")
    nifty = by_key.get("NIFTY50")
    return MarketStrip(
        as_of=as_of.astimezone(IST).isoformat(timespec="seconds"),
        market_open=open_now,
        delayed_minutes=DELAY_MINUTES if open_now else 0,
        stale=stale,
        indices=[IndexTick.model_validate(i) for i in snapshot["indices"]],
        mood=mood(
            vix["value"] if vix else None,
            vix["change_pct"] if vix else None,
            nifty["change_pct"] if nifty else None,
        ),
    )


def get_market_strip() -> MarketStrip:
    """The index strip, from cache when fresh; on a failed fetch, the last good snapshot marked stale.

    Raises ApiError(502, "price_fetch_failed") only when nothing has ever been fetched.
    """
    open_now = is_market_open()
    with _lock:
        cached = _cache["value"]
        if cached is not None and (monotonic() - _cache["at"]) < _ttl(open_now):
            return _build(cached, open_now)
        try:
            snapshot: Snapshot = {"indices": fetch_indices(), "fetched_at": now_ist().isoformat(timespec="seconds")}
            kv_set(KV_KEY, json.dumps(snapshot))
        except Exception as exc:
            fallback = cached or _load_last_good()
            if fallback is None:
                raise ApiError(502, "price_fetch_failed", "Prices are not available right now.") from exc
            strip = _build(fallback, open_now)
            strip.stale = True  # we tried and failed: say so
            return strip
        _cache["at"], _cache["value"] = monotonic(), snapshot
        return _build(snapshot, open_now)
