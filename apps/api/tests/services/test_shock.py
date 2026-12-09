"""app/services/shock.py: input limits, dedupe, the 409s, replay mode, reading results and streams."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from pathlib import Path

import pytest

from app.core.errors import ApiError
from app.core.events import EventBus
from app.data.universe import IST
from app.feed import evidence
from app.feed.ingest import RawItem
from app.services import shock as service
from app.services.feed import ensure_seeded
from app.shock import replay
from app.shock.models import ALREADY_COUNTED, REPLAY_NOTE, ShockView
from app.store.db import session
from tests.fixtures.shock import ShockEnv, Upload, count, isolate, run

ShockInput = service.ShockInput
AT = datetime(2026, 12, 10, 15, 42, tzinfo=IST)


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ShockEnv:
    return isolate(monkeypatch, tmp_path)


def _build(form: ShockInput) -> RawItem:
    raw, _preset = asyncio.run(service.build_raw(form, AT))
    return raw


def _refused(form: ShockInput) -> ApiError:
    with pytest.raises(ApiError) as caught:
        _build(form)
    return caught.value


# ---------- input limits, before any work ----------


def test_text_over_4000_characters_is_422() -> None:
    err = _refused(ShockInput(text="x" * 4001))
    assert (err.status, err.code) == (422, "too_long")
    assert "4,000" in err.detail


def test_long_source_name_is_422() -> None:
    assert _refused(ShockInput(text="TCS news", claimed_source="s" * 201)).code == "too_long"


@pytest.mark.parametrize("form", [ShockInput(), ShockInput(text="   ", url=" ")])
def test_an_empty_form_is_422(form: ShockInput) -> None:
    assert _refused(form).code == "empty_item"


def test_unknown_preset_is_422() -> None:
    assert _refused(ShockInput(preset="crash")).code == "unknown_preset"


@pytest.mark.parametrize("url", ["ftp://rbi.org.in/x", "javascript:alert(1)", "rbi.org.in", "https://" + "a" * 2001])
def test_bad_links_are_422(url: str) -> None:
    assert _refused(ShockInput(url=url)).code == "bad_url"


@pytest.mark.parametrize("content_type", ["text/plain", None, "image/png"])
def test_a_file_that_is_not_a_pdf_type_is_415(content_type: str | None) -> None:
    err = _refused(ShockInput(file=Upload("a.pdf", b"%PDF-1.4", content_type)))
    assert (err.status, err.code) == (415, "unsupported_file")


def test_a_pdf_type_without_pdf_bytes_is_415() -> None:
    assert _refused(ShockInput(file=Upload("a.pdf", b"MZ\x90\x00 not a pdf"))).code == "unsupported_file"


def test_a_file_over_5_mb_is_413_and_reading_stops_at_the_cap() -> None:
    upload = Upload("big.pdf", b"%PDF-" + b"0" * (service.MAX_FILE_BYTES + 10))
    err = _refused(ShockInput(file=upload))
    assert (err.status, err.code) == (413, "file_too_large")


def test_file_names_are_display_text_only() -> None:
    raw = _build(ShockInput(file=Upload("../../etc/passwd\x00.pdf", b"%PDF-1.4 x")))
    assert raw.file_name == "passwd.pdf"
    assert "/" not in raw.title
    assert _build(ShockInput(file=Upload(None, b"%PDF-1.4 x"))).file_name == "upload.pdf"
    assert _build(ShockInput(file=Upload("C:\\docs\\" + "n" * 300, b"%PDF-1.4 x"))).file_name == "n" * 120


def test_text_is_split_so_it_reads_once() -> None:
    raw = _build(ShockInput(text="RBI hikes the repo rate\nIt rose by 25 bps.", claimed_source=" WhatsApp "))
    assert (raw.title, raw.body, raw.claimed_source, raw.origin) == (
        "RBI hikes the repo rate",
        "It rose by 25 bps.",
        "WhatsApp",
        "user",
    )
    long_line = "word " * 80
    raw = _build(ShockInput(text=long_line))
    assert len(raw.title) <= service.TITLE_CHARS
    assert f"{raw.title} {raw.body}".split() == long_line.split()
    assert _build(ShockInput(text="x" * 300)).title == "x" * 200


def test_a_link_alone_becomes_the_title() -> None:
    raw = _build(ShockInput(url="https://www.rbi.org.in/a"))
    assert (raw.title, raw.url) == ("https://www.rbi.org.in/a", "https://www.rbi.org.in/a")


def test_a_preset_is_ignored_when_the_draft_was_edited() -> None:
    raw, preset = asyncio.run(service.build_raw(ShockInput(text="TCS edited text", preset="rate_hike"), AT))
    assert preset is None
    assert raw.title == "TCS edited text"


def test_a_pdf_with_a_link_keeps_both() -> None:
    raw = _build(ShockInput(file=Upload("n.pdf", b"%PDF-1.4 x"), url="https://www.nseindia.com/a"))
    assert raw.pdf is not None
    assert raw.url == "https://www.nseindia.com/a"


# ---------- submit: dedupe and the two 409s ----------


def test_the_same_item_twice_returns_the_earlier_shock(env: ShockEnv) -> None:
    first, status = run(ShockInput(preset="trick_pdf"))
    again, again_status = run(ShockInput(preset="trick_pdf"))
    assert status == 202
    assert again_status == 200
    assert again.shock_id == first.shock_id
    assert again.feed_id == first.feed_id
    assert again.note == ALREADY_COUNTED
    assert count("SELECT COUNT(*) FROM shocks") == 1


def test_a_seeded_sample_with_the_same_text_does_not_block_the_preset(env: ShockEnv) -> None:
    ensure_seeded()
    _body, status = run(ShockInput(preset="fake_fraud"))
    assert status == 202


def test_a_second_shock_while_one_runs_is_409_with_its_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "_active", "shk_0042")
    with pytest.raises(service.ShockBusyError) as caught:
        run(ShockInput(text="TCS wins a deal."))
    assert (caught.value.status, caught.value.code, caught.value.shock_id) == (409, "shock_in_progress", "shk_0042")
    assert service.active_shock() == "shk_0042"


def test_no_shock_during_a_full_run() -> None:
    with session() as conn:
        conn.execute(
            "INSERT INTO runs (kind, status, started_at) VALUES ('full', 'running', '2026-12-10T10:00:00+05:30')"
        )
    with pytest.raises(ApiError) as caught:
        run(ShockInput(text="TCS wins a deal."))
    assert (caught.value.status, caught.value.code) == (409, "run_in_progress")
    assert count("SELECT COUNT(*) FROM shocks") == 0


def test_the_lock_is_released_after_a_run() -> None:
    run(ShockInput(text="TCS wins a deal."))
    assert service.active_shock() is None
    _body, status = run(ShockInput(text="Infosys wins a deal."))
    assert status == 202


def test_free_form_input_never_reads_saved_evidence(env: ShockEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_saved(_name: str) -> evidence.PresetItem:
        raise AssertionError("free-form input read saved evidence")

    monkeypatch.setattr(evidence, "load_preset", no_saved)
    run(ShockInput(text="Reliance Industries chairman arrested in ₹12,000 cr fraud"))
    assert len(env.live.claims) == 1


# ---------- replay mode ----------


def test_replay_runs_only_when_switched_on_and_no_model_is_reachable(
    env: ShockEnv, set_env: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    set_env(SHOCK_REPLAY="1", MESH_API_KEY=None, LLM_PROVIDER="mesh")
    monkeypatch.setattr(service, "REPLAY_SPEED", 1000.0)
    body, status = run(ShockInput(preset="fake_fraud"))
    assert status == 202
    assert body.shock_id.startswith("shk_replay_")
    assert body.feed_id is None
    result = service.get_result(body.shock_id)
    assert result.replay_note == REPLAY_NOTE
    assert result.status == "done"
    assert result.outcome == "rejected"
    assert env.bus.history(body.shock_id)[-1].data["replay_note"] == REPLAY_NOTE
    for table in ("shocks", "feed", "runs", "llm_calls", "forecast_versions", "trades"):
        assert count(f"SELECT COUNT(*) FROM {table}") == 0  # noqa: S608 - fixed table names


def test_a_running_replay_reads_as_running(set_env: Callable[..., None]) -> None:
    set_env(SHOCK_REPLAY="1", MESH_API_KEY=None, LLM_PROVIDER="mesh")

    async def submit_only() -> ShockView:
        body, _ = await service.submit(ShockInput(preset="rate_hike"))
        view = service.get_result(body.shock_id)
        for task in list(service._tasks):
            task.cancel()
        await asyncio.gather(*list(service._tasks), return_exceptions=True)
        return view

    view = asyncio.run(submit_only())
    assert view.status == "running"
    assert view.replay_note == REPLAY_NOTE


def test_replay_is_off_for_free_form_input_and_when_a_key_is_set(env: ShockEnv, set_env: Callable[..., None]) -> None:
    set_env(SHOCK_REPLAY="1", MESH_API_KEY=None, LLM_PROVIDER="mesh")
    body, _ = run(ShockInput(text="TCS wins a deal."))
    assert not body.shock_id.startswith("shk_replay_")
    set_env(MESH_API_KEY="test-key")
    body, _ = run(ShockInput(preset="trick_pdf"))
    assert not body.shock_id.startswith("shk_replay_")


def test_replay_without_a_recording_is_503(
    set_env: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    set_env(SHOCK_REPLAY="1", MESH_API_KEY=None, LLM_PROVIDER="mesh")
    monkeypatch.setattr(replay, "REPLAY_DIR", tmp_path)
    with pytest.raises(ApiError) as caught:
        run(ShockInput(preset="rate_hike"))
    assert (caught.value.status, caught.value.code) == (503, "llm_unavailable")
    (tmp_path / "rate_hike.jsonl").write_text('{"t": 0, "event": "cost", "data": {}}\n', encoding="utf-8")
    with pytest.raises(ApiError, match="incomplete"):
        run(ShockInput(preset="rate_hike"))


# ---------- reading ----------


def test_unknown_shocks_are_404() -> None:
    with pytest.raises(ApiError) as caught:
        service.get_result("shk_9999")
    assert (caught.value.status, caught.value.code) == (404, "unknown_shock")
    with pytest.raises(ApiError):
        service.event_frames("shk_9999")


def test_a_running_shock_reads_as_running_with_its_item() -> None:
    async def submit_only() -> ShockView:
        body, _ = await service.submit(ShockInput(preset="trick_pdf"))
        view = service.get_result(body.shock_id)
        await asyncio.gather(*list(service._tasks))
        return view

    view = asyncio.run(submit_only())
    assert view.status == "running"
    assert view.item.title == "TCS_analyst_note.pdf"
    assert view.item.trust_reason == "Being checked now."


def test_the_result_is_rebuilt_after_the_run(env: ShockEnv) -> None:
    body, _ = run(ShockInput(preset="trick_pdf"))
    view = service.get_result(body.shock_id)
    assert view.status == "done"
    assert view.outcome == "quarantined"


async def _read(frames: AsyncIterator[str]) -> list[str]:
    return [frame async for frame in frames]


def test_a_late_reader_gets_numbered_frames_ending_with_done(env: ShockEnv) -> None:
    body, _ = run(ShockInput(preset="trick_pdf"))
    frames = asyncio.run(_read(service.event_frames(body.shock_id)))
    assert frames[0].startswith("id: 1\nevent: step\n")
    assert [f.split("\n", 1)[0] for f in frames] == [f"id: {n}" for n in range(1, len(frames) + 1)]
    assert "event: done" in frames[-1]


def test_after_a_restart_the_stream_is_replayed_from_the_database(
    env: ShockEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    body, _ = run(ShockInput(preset="trick_pdf"))
    live = asyncio.run(_read(service.event_frames(body.shock_id)))
    monkeypatch.setattr(service, "bus", EventBus())  # a new process: the in-memory history is gone
    stored = asyncio.run(_read(service.event_frames(body.shock_id)))
    assert stored == live


def test_heartbeat_frames_are_not_numbered() -> None:
    async def frames() -> AsyncIterator[str]:
        for frame in (": heartbeat\n\n", "event: step\ndata: {}\n\n"):
            yield frame

    assert asyncio.run(_read(service._with_ids(frames()))) == [": heartbeat\n\n", "id: 1\nevent: step\ndata: {}\n\n"]
