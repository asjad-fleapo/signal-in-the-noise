"""Spend guard: who may start paid LLM work, and how often (issue #70).

The Mesh key behind every model call has a small spend cap, so every route that can start paid work
checks here first. Nothing here calls a model; every ₹ figure is measured from `llm_calls`.

- `check_run_token(provided)`: `POST /api/runs` needs the `X-Run-Token` header to equal the server's
  `RUN_TRIGGER_TOKEN`, compared in constant time. No token set on the server locks runs (fail closed).
- `check_run_cooldown(now)`: at least `RUN_COOLDOWN_MIN` minutes between two full (40-stock) runs,
  measured from the `runs` table, so a restart does not reset it.
- `check_daily_cap(now)`: today's (IST) LLM spend, summed from `llm_calls` over today's runs (full and
  shock), must be under `DAILY_SPEND_CAP_INR`.
- `check_shock_live(ip, now)` / `record_shock_live(ip, now)`: live Market Shock checks are limited per
  client IP per hour (in memory) and per IST day (counted from the `runs` table).

Each refusal is an `ApiError` with a stable code and, for 429s, a `Retry-After` in seconds.
"""

from __future__ import annotations

import hmac
import math
import threading
import time
from collections import deque
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.core.errors import ApiError
from app.data import universe
from app.store.db import session

HOUR_S = 3600.0


def check_run_token(provided: str | None) -> None:
    """Allow a run only with the server's secret. 403 `runs_locked` / 401 `run_token_required` / 403 invalid."""
    expected = get_settings().guard.run_trigger_token
    if not expected:
        raise ApiError(403, "runs_locked", "Starting a new run is switched off on this server. Showing the last run.")
    if not provided:
        raise ApiError(401, "run_token_required", "Only the project owner can start a new run: it uses paid AI calls.")
    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise ApiError(403, "run_token_invalid", "That run key is not right, so no run was started.")


def _ist_day(now: datetime) -> str:
    return now.astimezone(universe.IST).date().isoformat()


def _seconds_to_midnight(now: datetime) -> int:
    local = now.astimezone(universe.IST)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return math.ceil((midnight - local).total_seconds())


def spent_today_inr(now: datetime | None = None) -> float:
    """Rupees spent on model calls by runs (full and shock) started on `now`'s IST day, from `llm_calls`."""
    day = _ist_day(now or universe.now_ist())
    with session() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(c.inr), 0) AS inr FROM llm_calls c JOIN runs r ON r.id = c.run_id"
            " WHERE substr(r.started_at, 1, 10) = ?",
            (day,),
        ).fetchone()
    return float(row["inr"])


def check_daily_cap(now: datetime | None = None) -> None:
    """429 `daily_spend_cap` once today's measured LLM spend reaches `DAILY_SPEND_CAP_INR`."""
    at = now or universe.now_ist()
    cap = get_settings().guard.daily_spend_cap_inr
    if spent_today_inr(at) >= cap:
        raise ApiError(
            429,
            "daily_spend_cap",
            f"Today's AI budget (₹{cap:,.0f}) is used up. New paid checks start again after midnight IST.",
            retry_after_s=_seconds_to_midnight(at),
        )


def check_run_cooldown(now: datetime | None = None) -> None:
    """429 `run_cooldown` if the last full (40-stock) run started less than `RUN_COOLDOWN_MIN` ago."""
    minutes = get_settings().guard.run_cooldown_min
    if minutes <= 0:
        return
    at = now or universe.now_ist()
    with session() as conn:
        row = conn.execute(
            "SELECT started_at FROM runs WHERE kind = 'full' AND stocks_total >= ? ORDER BY id DESC LIMIT 1",
            (universe.UNIVERSE_SIZE,),
        ).fetchone()
    if row is None:
        return
    wait = datetime.fromisoformat(row["started_at"]) + timedelta(minutes=minutes) - at
    if wait.total_seconds() > 0:
        raise ApiError(
            429,
            "run_cooldown",
            f"A full run started recently. The next one can start in about {math.ceil(wait.total_seconds() / 60)} min.",
            retry_after_s=math.ceil(wait.total_seconds()),
        )


# ---------- Market Shock: live checks per IP and per day ----------


class _Window:
    """Hits per key in the last `span_s` seconds (monotonic clock), thread-safe."""

    def __init__(self, span_s: float) -> None:
        self.span_s = span_s
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _live(self, key: str, now: float) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.span_s:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return deque()
        return hits

    def retry_after(self, key: str, limit: int, now: float) -> int | None:
        """Seconds until `key` may go again, or None if it is under `limit`."""
        with self._lock:
            hits = self._live(key, now)
            if len(hits) < limit:
                return None
            return max(math.ceil(hits[0] + self.span_s - now), 1)

    def add(self, key: str, now: float) -> None:
        with self._lock:
            self._hits.setdefault(key, deque()).append(now)


_per_ip = _Window(HOUR_S)


def reset() -> None:
    """Forget the in-memory per-IP windows (tests)."""
    global _per_ip
    _per_ip = _Window(HOUR_S)


def client_ip(forwarded_for: str | None, peer: str | None) -> str:
    """The caller's address for rate limits: the last `X-Forwarded-For` hop (added by our own proxy, so a
    client cannot forge it), else the socket peer, else "unknown"."""
    hops = [h.strip() for h in (forwarded_for or "").split(",") if h.strip()]
    return (hops[-1] if hops else peer or "unknown")[:64]


def _shocks_today(now: datetime) -> int:
    with session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM runs WHERE kind = 'shock' AND substr(started_at, 1, 10) = ?",
            (_ist_day(now),),
        ).fetchone()
    return int(row["n"])


def check_shock_live(ip: str, now: datetime | None = None, *, clock: float | None = None) -> None:
    """429 `shock_rate_limited` past the per-IP-hour or per-day live-check limit; then the daily ₹ cap."""
    at = now or universe.now_ist()
    guard = get_settings().guard
    wait = _per_ip.retry_after(ip, guard.shock_live_per_ip_per_hour, time.monotonic() if clock is None else clock)
    if wait is not None:
        raise ApiError(
            429,
            "shock_rate_limited",
            f"You have run {guard.shock_live_per_ip_per_hour} live checks this hour. Try again in about"
            f" {math.ceil(wait / 60)} min, or pick a sample.",
            retry_after_s=wait,
        )
    if _shocks_today(at) >= guard.shock_live_per_day:
        raise ApiError(
            429,
            "shock_rate_limited",
            f"Today's {guard.shock_live_per_day} live checks are used up. Samples still play back; new live"
            " checks start again after midnight IST.",
            retry_after_s=_seconds_to_midnight(at),
        )
    check_daily_cap(at)


def record_shock_live(ip: str, *, clock: float | None = None) -> None:
    """Count one live Market Shock check against `ip`'s hourly window."""
    _per_ip.add(ip, time.monotonic() if clock is None else clock)
