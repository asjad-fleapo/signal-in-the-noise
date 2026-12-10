"""app/api/shock.py: multipart POST, limits, 409 bodies, dedupe, live-check rate limits, SSE and the result."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data import universe
from app.services import shock as service
from app.shock.models import ALREADY_COUNTED
from app.store.db import session
from tests.fixtures.shock import ShockEnv, isolate


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ShockEnv:
    return isolate(monkeypatch, tmp_path)


def _events(client: TestClient, shock_id: str) -> list[tuple[str, dict[str, object]]]:
    """Read the stream to its end: (event name, data) per frame, checking ids rise by one."""
    with client.stream("GET", f"/api/shock/{shock_id}/events") as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/event-stream")
        body = "".join(res.iter_text())
    frames = [f for f in body.split("\n\n") if f and not f.startswith(":")]
    out: list[tuple[str, dict[str, object]]] = []
    for n, frame in enumerate(frames, start=1):
        lines = dict(line.split(": ", 1) for line in frame.split("\n"))
        assert lines["id"] == str(n)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_preset_post_streams_to_done_and_the_result_is_readable(client: TestClient) -> None:
    res = client.post("/api/shock", data={"preset": "trick_pdf"})
    assert res.status_code == 202
    body = res.json()
    assert body["shock_id"].startswith("shk_")
    assert body["feed_id"].startswith("fd_")
    events = _events(client, body["shock_id"])
    assert events[-1][0] == "done"
    result = client.get(f"/api/shock/{body['shock_id']}").json()
    assert result == events[-1][1]
    assert result["outcome"] == "quarantined"
    assert result["stopped_at"] == "scan"


def test_text_and_file_posts_are_accepted(client: TestClient) -> None:
    res = client.post("/api/shock", data={"text": "TCS wins a large deal.", "claimed_source": "A friend"})
    assert res.status_code == 202
    _events(client, res.json()["shock_id"])
    pdf = b"%PDF-1.4\nbroken on purpose"
    res = client.post("/api/shock", files={"file": ("note.pdf", pdf, "application/pdf")})
    assert res.status_code == 202
    events = _events(client, res.json()["shock_id"])
    assert events[-1][1]["outcome"] == "held"


def test_limits_are_checked_before_any_work(client: TestClient) -> None:
    too_long = client.post("/api/shock", data={"text": "x" * 4001})
    assert too_long.status_code == 422
    assert too_long.json()["code"] == "too_long"
    big = client.post("/api/shock", files={"file": ("a.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024), "application/pdf")})
    assert big.status_code == 413
    assert big.json()["code"] == "file_too_large"
    wrong = client.post("/api/shock", files={"file": ("a.txt", b"hello", "text/plain")})
    assert wrong.status_code == 415
    assert wrong.json()["code"] == "unsupported_file"
    empty = client.post("/api/shock", data={})
    assert empty.status_code == 422
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM shocks").fetchone()[0] == 0


def test_a_repeat_returns_the_earlier_shock_with_200(client: TestClient) -> None:
    first = client.post("/api/shock", data={"preset": "trick_pdf"}).json()
    _events(client, first["shock_id"])
    again = client.post("/api/shock", data={"preset": "trick_pdf"})
    assert again.status_code == 200
    assert again.json() == {"shock_id": first["shock_id"], "feed_id": first["feed_id"], "note": ALREADY_COUNTED}


def test_409_while_a_shock_runs_carries_its_id(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "_active", "shk_0007")
    res = client.post("/api/shock", data={"text": "TCS wins a deal."})
    assert res.status_code == 409
    assert res.json() == {"detail": res.json()["detail"], "code": "shock_in_progress", "shock_id": "shk_0007"}


def test_409_during_a_full_run(client: TestClient) -> None:
    with session() as conn:
        conn.execute(
            "INSERT INTO runs (kind, status, started_at) VALUES ('full', 'queued', ?)", ("2026-12-10T10:00:00+05:30",)
        )
    res = client.post("/api/shock", data={"text": "TCS wins a deal."})
    assert res.status_code == 409
    assert res.json()["code"] == "run_in_progress"


def test_unknown_and_malformed_ids(client: TestClient) -> None:
    assert client.get("/api/shock/shk_0404").json()["code"] == "unknown_shock"
    assert client.get("/api/shock/shk_0404/events").status_code == 404
    assert client.get("/api/shock/..%2Fsecrets").status_code in (404, 422)
    assert client.get("/api/shock/DROP TABLE").status_code == 422


def test_no_route_serves_the_quarantine_folder(client: TestClient, env: ShockEnv) -> None:
    shock_id = client.post("/api/shock", data={"preset": "trick_pdf"}).json()["shock_id"]
    _events(client, shock_id)
    [saved] = list(env.quarantine.iterdir())
    paths = [getattr(r, "path", "") for r in client.app.routes]  # type: ignore[attr-defined]
    assert not any("quarantine" in p for p in paths)
    assert client.get(f"/app/store/quarantine/{saved.name}").status_code == 404
    assert client.get(f"/quarantine/{saved.name}").status_code == 404


def test_json_responses_carry_the_disclaimer(client: TestClient) -> None:
    res = client.get("/api/shock/shk_0404")
    assert res.headers["x-disclaimer"] == "education-not-advice; paper-trades-only"


# ---------- live-check rate limits (issue #70) ----------


def _from(ip: str) -> dict[str, str]:
    return {"X-Forwarded-For": f"203.0.113.9, {ip}"}  # the last hop is the one our proxy added


def test_live_checks_are_limited_per_ip_but_repeats_are_free(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(SHOCK_LIVE_PER_IP_PER_HOUR="1")
    first = client.post("/api/shock", data={"text": "TCS wins a deal."}, headers=_from("198.51.100.1"))
    assert first.status_code == 202
    _events(client, first.json()["shock_id"])
    again = client.post("/api/shock", data={"text": "Infosys wins a deal."}, headers=_from("198.51.100.1"))
    assert again.status_code == 429
    assert again.json()["code"] == "shock_rate_limited"
    assert 1 <= int(again.headers["Retry-After"]) <= 3600
    repeat = client.post("/api/shock", data={"text": "TCS wins a deal."}, headers=_from("198.51.100.1"))
    assert repeat.status_code == 200  # "already counted" spends nothing, so it is never limited
    assert repeat.json()["shock_id"] == first.json()["shock_id"]
    other = client.post("/api/shock", data={"text": "Infosys wins a deal."}, headers=_from("198.51.100.2"))
    assert other.status_code == 202


def test_live_checks_are_limited_per_day(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(SHOCK_LIVE_PER_DAY="1")
    first = client.post("/api/shock", data={"text": "TCS wins a deal."}, headers=_from("198.51.100.1"))
    _events(client, first.json()["shock_id"])
    res = client.post("/api/shock", data={"text": "Infosys wins a deal."}, headers=_from("198.51.100.2"))
    assert res.status_code == 429
    assert res.json()["code"] == "shock_rate_limited"
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM shocks").fetchone()[0] == 1


def test_a_limited_preset_plays_its_recording(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(SHOCK_LIVE_PER_IP_PER_HOUR="1")
    first = client.post("/api/shock", data={"text": "TCS wins a deal."}, headers=_from("198.51.100.1"))
    _events(client, first.json()["shock_id"])
    res = client.post("/api/shock", data={"preset": "rate_hike"}, headers=_from("198.51.100.1"))
    assert res.status_code == 202
    assert res.json()["shock_id"].startswith("shk_replay_")
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM shocks").fetchone()[0] == 1  # the replay wrote nothing


def test_daily_spend_cap_stops_live_checks(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(DAILY_SPEND_CAP_INR="10")
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO runs (kind, status, started_at) VALUES ('shock', 'done', ?)",
            (universe.now_ist().isoformat(timespec="seconds"),),
        )
        conn.execute("INSERT INTO llm_calls (run_id, agent, inr) VALUES (?, 'judge', 12.5)", (cur.lastrowid,))
    res = client.post("/api/shock", data={"text": "TCS wins a deal."})
    assert res.status_code == 429
    assert res.json()["code"] == "daily_spend_cap"
