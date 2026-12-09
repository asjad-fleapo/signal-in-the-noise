"""Routes for runs (api-contract.md §3–5): start, 409 while running, reads, SSE framing and replay."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.llm.providers import set_provider
from app.services import runs as service
from tests.fixtures.runs.desk import DeskFake, go_offline

EVENTS = {"stock_start", "stage", "turn", "stock_done", "cost", "done", "error"}


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    go_offline(monkeypatch)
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
