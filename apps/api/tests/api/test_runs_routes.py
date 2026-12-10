"""Routes for runs (api-contract.md §3–5): start (owner token, cooldown, ₹ cap), 409 while running, reads, SSE."""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.data import universe
from app.llm.providers import set_provider
from app.services import runs as service
from app.store.db import session
from tests.fixtures.runs.desk import DeskFake, go_offline

EVENTS = {"stock_start", "stage", "turn", "stock_done", "cost", "done", "error"}


TOKEN = secrets.token_hex(12)  # a fresh owner key per test session, never a literal


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None], client: TestClient) -> Iterator[None]:
    """No network, a fake desk, and the owner's run token on every request (tests below remove it)."""
    go_offline(monkeypatch)
    set_env(RUN_TRIGGER_TOKEN=TOKEN, RUN_COOLDOWN_MIN="30", DAILY_SPEND_CAP_INR="150")
    client.headers["X-Run-Token"] = TOKEN
    fake = DeskFake()
    set_provider(fake)
    yield
    set_provider(None)
    service.reset()


def finish(client: TestClient, run_id: int, timeout_s: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        body: dict[str, Any] = client.get(f"/api/runs/{run_id}").json()
        if body["status"] in ("done", "partial", "failed") and service.active_run() is None:
            return body
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish")


def frames(client: TestClient, run_id: int) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    with client.stream("GET", f"/api/runs/{run_id}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        text = "".join(response.iter_text())
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        if lines[0].startswith("event: "):
            out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


def test_no_run_yet(client: TestClient) -> None:
    response = client.get("/api/runs/latest")
    assert response.status_code == 404
    assert response.json()["code"] == "no_run_yet"
    assert client.get("/api/runs").json() == {"runs": []}
    missing = client.get("/api/runs/9")
    assert missing.status_code == 404
    assert missing.json()["code"] == "unknown_run"
    assert client.get("/api/runs/9/events").status_code == 404


def test_start_follow_and_read_a_run(client: TestClient) -> None:
    started = client.post("/api/runs", json={"tickers": ["HDFCBANK", "TCS"]})
    assert started.status_code == 202
    run_id = started.json()["run_id"]
    body = finish(client, run_id)
    assert body["status"] == "done"
    assert body["stocks_done"] == 2
    assert body["kind"] == "full"
    assert body["stages"]
    assert body["log"]
    assert body["cost"]["llm_calls"] > 0
    assert {s["agent"] for s in body["stages"]} == {"research", "bull", "bear", "skeptic", "verifier", "judge"}
    latest = client.get("/api/runs/latest").json()
    assert latest["id"] == run_id and "stages" not in latest or latest["stages"] is None
    listed = client.get("/api/runs?limit=5").json()["runs"]
    assert [r["id"] for r in listed] == [run_id]
    events = frames(client, run_id)  # a late subscriber gets the whole history
    names = [n for n, _ in events]
    assert set(names) <= EVENTS
    assert names[-1] == "done"
    assert events[-1][1] == {"run_id": run_id, "status": "done"}
    start = next(d for n, d in events if n == "stock_start")
    assert set(start) == {"ticker", "index", "total"}
    assert start["total"] == 2
    stage = next(d for n, d in events if n == "stage")
    assert set(stage) == {"ticker", "agent", "state", "ms", "cached"}
    turn = next(d for n, d in events if n == "turn")
    assert set(turn) == {"ticker", "turn"}
    assert {"id", "agent", "round", "text"} <= set(turn["turn"])
    assert client.get("/api/forecasts").json()["run"]["id"] == run_id


def test_post_while_running_is_409(client: TestClient) -> None:
    service._state.active = 12
    response = client.post("/api/runs", json={})
    assert response.status_code == 409
    assert response.json()["code"] == "run_in_progress"


@pytest.mark.parametrize(
    "body",
    [{"tickers": ["NOPE"]}, {"tickers": ["ITC", "ITC"]}, {"tickers": []}, {"tickers": ["ITC"], "x": 1}],
)
def test_bad_bodies_are_422(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/api/runs", json=body).status_code == 422


def test_retry_one_ticker(client: TestClient) -> None:
    first = finish(client, client.post("/api/runs", json={"tickers": ["HDFCBANK", "ITC"]}).json()["run_id"])
    retry = client.post("/api/runs", json={"tickers": ["ITC"]})
    assert retry.status_code == 202
    body = finish(client, retry.json()["run_id"])
    assert (body["stocks_total"], body["status"]) == (1, "done")
    forecasts = {f["ticker"]: f for f in client.get("/api/forecasts").json()["forecasts"]}
    assert forecasts["ITC"]["version"] == 2
    assert forecasts["HDFCBANK"]["version"] == 1
    assert client.get("/api/forecasts").json()["run"]["id"] == first["id"]


def test_post_without_a_body_runs_every_stock(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []

    async def fake_start(tickers: list[str] | None = None) -> int:
        seen.append(len(tickers or []))
        return 3

    monkeypatch.setattr(service, "start_run", fake_start)
    assert client.post("/api/runs").json() == {"run_id": 3}
    assert seen == [0]


# ---------- the spend guard (issue #70) ----------


def _past_run(minutes_ago: float, *, total: int = universe.UNIVERSE_SIZE, inr: float = 0.0) -> None:
    started = universe.now_ist() - timedelta(minutes=minutes_ago)
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO runs (kind, status, started_at, stocks_total, model_json, data_sources_json, cost_json)"
            " VALUES ('full', 'done', ?, ?, '{}', '[]', '{}')",
            (started.isoformat(timespec="seconds"), total),
        )
        conn.execute("INSERT INTO llm_calls (run_id, agent, inr) VALUES (?, 'judge', ?)", (cur.lastrowid, inr))


def _no_start(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    started: list[object] = []

    async def fake_start(tickers: list[str] | None = None) -> int:
        started.append(tickers)
        return 99

    monkeypatch.setattr(service, "start_run", fake_start)
    return started


def test_no_token_is_401_and_starts_nothing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    started = _no_start(monkeypatch)
    del client.headers["X-Run-Token"]
    response = client.post("/api/runs", json={})
    assert response.status_code == 401
    assert response.json()["code"] == "run_token_required"
    assert started == []


@pytest.mark.parametrize("bad", ["wrong", TOKEN[:-1], TOKEN + "x", TOKEN.upper(), " " + TOKEN])
def test_wrong_token_is_403(client: TestClient, monkeypatch: pytest.MonkeyPatch, bad: str) -> None:
    started = _no_start(monkeypatch)
    client.headers["X-Run-Token"] = bad
    response = client.post("/api/runs", json={"tickers": ["ITC"]})
    assert response.status_code == 403
    assert response.json()["code"] == "run_token_invalid"
    assert started == []


def test_server_without_a_token_is_locked(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    started = _no_start(monkeypatch)
    set_env(RUN_TRIGGER_TOKEN=None)
    response = client.post("/api/runs", json={})
    assert response.status_code == 403
    assert response.json()["code"] == "runs_locked"
    assert started == []


def test_overlong_token_is_422(client: TestClient) -> None:
    client.headers["X-Run-Token"] = "a" * 300
    assert client.post("/api/runs", json={}).status_code == 422


def test_full_run_within_cooldown_is_429(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    started = _no_start(monkeypatch)
    _past_run(minutes_ago=10)
    response = client.post("/api/runs", json={})
    assert response.status_code == 429
    assert response.json()["code"] == "run_cooldown"
    assert 1 <= int(response.headers["Retry-After"]) <= 20 * 60
    assert started == []
    every = client.post("/api/runs", json={"tickers": list(universe.TICKERS)})  # all 40 by name is a full run
    assert every.json()["code"] == "run_cooldown"
    retry = client.post("/api/runs", json={"tickers": ["ITC"]})  # a small re-run is not held by the cooldown
    assert retry.status_code == 202
    assert started == [["ITC"]]


def test_cooldown_ends_and_ignores_small_reruns(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    started = _no_start(monkeypatch)
    _past_run(minutes_ago=31)
    _past_run(minutes_ago=1, total=2)  # a re-run of two stocks does not restart the clock
    assert client.post("/api/runs", json={}).status_code == 202
    assert started == [None]


def test_cooldown_zero_switches_it_off(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    started = _no_start(monkeypatch)
    set_env(RUN_COOLDOWN_MIN="0")
    _past_run(minutes_ago=1)
    assert client.post("/api/runs", json={}).status_code == 202
    assert started == [None]


def test_daily_cap_is_429_for_any_run(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    started = _no_start(monkeypatch)
    _past_run(minutes_ago=120, inr=90.0)
    _past_run(minutes_ago=60, inr=60.0)  # ₹150 today: the cap
    for body in ({}, {"tickers": ["ITC"]}):
        response = client.post("/api/runs", json=body)
        assert response.status_code == 429
        assert response.json()["code"] == "daily_spend_cap"
        assert int(response.headers["Retry-After"]) >= 1
    assert started == []


def test_busy_wins_over_cooldown(client: TestClient) -> None:
    _past_run(minutes_ago=1)
    service._state.active = 12
    assert client.post("/api/runs", json={}).json()["code"] == "run_in_progress"
