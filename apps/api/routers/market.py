"""GET /api/market → MarketStrip (top-bar strip, open/closed, data age, mood).

Cache: 60 s in market hours, 15 min otherwise. The last good value is also kept
in the kv table, so after a restart or a failed fetch we return it with
stale=true instead of a 5xx.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime

from fastapi import APIRouter

from data.market import fetch_indices
from data.universe import IST, is_market_open, last_close, now_ist
from errors import ApiError
from explain.mood import mood
from models import MarketStrip
from store.db import kv_get, kv_set

router = APIRouter(prefix="/api", tags=["market"])

DELAY_MINUTES = 15
STALE_AFTER_S = 30 * 60
KV_KEY = "market.last_good"

_lock = threading.Lock()
_cache: dict = {"at": 0.0, "value": None}  # value = {"indices": [...], "fetched_at": iso}


def _ttl(open_now: bool) -> int:
    return 60 if open_now else 15 * 60


def _load_last_good() -> dict | None:
    raw = kv_get(KV_KEY)
    return json.loads(raw) if raw else None


def _build(snapshot: dict, open_now: bool) -> MarketStrip:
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
        indices=snapshot["indices"],
        mood=mood(
            vix["value"] if vix else None,
            vix["change_pct"] if vix else None,
            nifty["change_pct"] if nifty else None,
        ),
    )


@router.get("/market", response_model=MarketStrip)
def market() -> MarketStrip:
    open_now = is_market_open()
    with _lock:
        fresh = _cache["value"] and (time.monotonic() - _cache["at"]) < _ttl(open_now)
        if not fresh:
            try:
                snapshot = {"indices": fetch_indices(), "fetched_at": now_ist().isoformat(timespec="seconds")}
                kv_set(KV_KEY, json.dumps(snapshot))
            except Exception:
                snapshot = _cache["value"] or _load_last_good()
                if snapshot is None:
                    raise ApiError(502, "price_fetch_failed", "Prices are not available right now.")
                strip = _build(snapshot, open_now)
                strip.stale = True  # we tried and failed: say so
                return strip
            _cache.update(at=time.monotonic(), value=snapshot)
        return _build(_cache["value"], open_now)
