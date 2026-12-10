"""app/services/spend_guard.py: run token, cooldown, daily ₹ cap from `llm_calls`, live Market Shock limits."""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.data import universe
from app.services import spend_guard as guard
from app.store.db import session

KEY = secrets.token_hex(8)
NOON = datetime(2026, 12, 10, 12, 0, tzinfo=universe.IST)


@pytest.fixture(autouse=True)
def fresh() -> Iterator[None]:
    guard.reset()
    yield
    guard.reset()


def _run(kind: str, started: datetime, *, total: int = 40, inr: float = 0.0) -> None:
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO runs (kind, status, started_at, stocks_total) VALUES (?, 'done', ?, ?)",
            (kind, started.isoformat(timespec="seconds"), total),
        )
        if inr:
            conn.execute("INSERT INTO llm_calls (run_id, agent, inr) VALUES (?, 'judge', ?)", (cur.lastrowid, inr))


def _code(call: Callable[[], None]) -> tuple[int, str, int | None]:
    with pytest.raises(ApiError) as caught:
        call()
    return caught.value.status, caught.value.code, caught.value.retry_after_s


def test_token_checks(set_env: Callable[..., None]) -> None:
    set_env(RUN_TRIGGER_TOKEN=None)
    assert _code(lambda: guard.check_run_token("anything"))[:2] == (403, "runs_locked")
    set_env(RUN_TRIGGER_TOKEN=f"  {KEY}  ")  # surrounding spaces in the env value are ignored
    assert _code(lambda: guard.check_run_token(None))[:2] == (401, "run_token_required")
    assert _code(lambda: guard.check_run_token(""))[:2] == (401, "run_token_required")
    assert _code(lambda: guard.check_run_token(KEY[:-1] + "x"))[:2] == (403, "run_token_invalid")
    guard.check_run_token(KEY)


def test_spent_today_counts_only_todays_runs() -> None:
    _run("full", NOON - timedelta(hours=2), inr=40.0)
    _run("shock", NOON - timedelta(hours=1), inr=2.5)
    _run("full", NOON - timedelta(days=1), inr=90.0)  # yesterday
    assert guard.spent_today_inr(NOON) == pytest.approx(42.5)
    assert guard.spent_today_inr(NOON + timedelta(days=1)) == 0.0


def test_daily_cap_and_retry_after_midnight(set_env: Callable[..., None]) -> None:
    set_env(DAILY_SPEND_CAP_INR="50")
    _run("full", NOON - timedelta(hours=2), inr=49.0)
    guard.check_daily_cap(NOON)
    _run("shock", NOON - timedelta(hours=1), inr=1.0)
    status, code, retry = _code(lambda: guard.check_daily_cap(NOON))
    assert (status, code) == (429, "daily_spend_cap")
    assert retry == 12 * 3600  # noon to midnight IST


def test_cooldown(set_env: Callable[..., None]) -> None:
    guard.check_run_cooldown(NOON)  # no full run yet
    _run("full", NOON - timedelta(minutes=20))
    _run("shock", NOON - timedelta(minutes=1))  # shocks do not count
    status, code, retry = _code(lambda: guard.check_run_cooldown(NOON))
    assert (status, code, retry) == (429, "run_cooldown", 600)
    guard.check_run_cooldown(NOON + timedelta(minutes=10))
    set_env(RUN_COOLDOWN_MIN="0")
    guard.check_run_cooldown(NOON)


def test_client_ip() -> None:
    assert guard.client_ip("1.1.1.1, 2.2.2.2", "10.0.0.1") == "2.2.2.2"
    assert guard.client_ip(" , ", "10.0.0.1") == "10.0.0.1"
    assert guard.client_ip(None, None) == "unknown"
    assert len(guard.client_ip("x" * 500, None)) == 64


def test_shock_per_ip_window(set_env: Callable[..., None]) -> None:
    set_env(SHOCK_LIVE_PER_IP_PER_HOUR="2")
    for t in (0.0, 100.0):
        guard.check_shock_live("a", NOON, clock=t)
        guard.record_shock_live("a", clock=t)
    status, code, retry = _code(lambda: guard.check_shock_live("a", NOON, clock=200.0))
    assert (status, code, retry) == (429, "shock_rate_limited", 3400)
    guard.check_shock_live("b", NOON, clock=200.0)  # another caller is not held
    guard.check_shock_live("a", NOON, clock=3600.0)  # the first hit has left the window


def test_shock_per_day(set_env: Callable[..., None]) -> None:
    set_env(SHOCK_LIVE_PER_DAY="2")
    _run("shock", NOON - timedelta(hours=3))
    guard.check_shock_live("a", NOON, clock=0.0)
    _run("shock", NOON - timedelta(hours=2))
    assert _code(lambda: guard.check_shock_live("a", NOON, clock=0.0))[:2] == (429, "shock_rate_limited")
    guard.check_shock_live("a", NOON + timedelta(days=1), clock=0.0)  # a new IST day


def test_shock_respects_the_daily_cap(set_env: Callable[..., None]) -> None:
    set_env(DAILY_SPEND_CAP_INR="5")
    _run("full", NOON - timedelta(hours=1), inr=5.0)
    assert _code(lambda: guard.check_shock_live("a", NOON, clock=0.0))[:2] == (429, "daily_spend_cap")
