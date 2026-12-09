"""app/shock/replay.py: recorded streams, played with their timings, always labelled, nothing written."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from app.core.events import EventBus
from app.shock import replay
from app.shock.models import REPLAY_NOTE, STEPS


@pytest.mark.parametrize("preset", ["rate_hike", "fake_fraud", "trick_pdf"])
def test_every_preset_has_a_complete_recording(preset: str) -> None:
    events = replay.recording(preset)
    assert [e.t for e in events] == sorted(e.t for e in events)
    assert events[-1].event == "done"
    ends = [e.data["step"] for e in events if e.event == "step" and e.data["state"] != "active"]
    assert ends == list(STEPS)


@pytest.mark.parametrize("name", ["missing", "../replay/rate_hike", ""])
def test_unknown_recordings_are_refused(name: str) -> None:
    with pytest.raises(KeyError):
        replay.recording(name)


def test_play_relabels_the_result_and_closes_the_stream() -> None:
    bus = EventBus()
    events = replay.recording("trick_pdf")
    result = asyncio.run(replay.play("shk_replay_1", events, channel=bus, speed=1000))
    assert result is not None
    assert result.id == "shk_replay_1"
    assert result.replay_note == REPLAY_NOTE
    assert result.item.shock_id == "shk_replay_1"
    history = bus.history("shk_replay_1")
    assert len(history) == len(events)
    assert history[-1].data["replay_note"] == REPLAY_NOTE
    assert bus.is_closed("shk_replay_1")


def test_play_keeps_the_recorded_spacing(tmp_path: Path) -> None:
    rows = [{"t": 0, "event": "step", "data": {"step": "received"}}, {"t": 150, "event": "cost", "data": {}}]
    (tmp_path / "slow.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n\n", encoding="utf-8")
    events = replay.recording("slow", tmp_path)
    loop = asyncio.new_event_loop()
    try:
        started = loop.time()
        assert loop.run_until_complete(replay.play("k", events, channel=EventBus())) is None
        assert loop.time() - started >= 0.14
    finally:
        loop.close()
