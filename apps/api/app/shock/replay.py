"""Replay of a recorded preset run (market-shock.md §6): `SHOCK_REPLAY=1` and the model provider unreachable.

A replay re-sends a recorded event stream from `fixtures/shock/replay/{preset}.jsonl` with its original
timings. It is always labelled ("Replay of a recorded run" on the result), its cost is shown as
recorded, and it writes nothing: no shock, feed, run, ledger or book row. The result lives only in memory.

Each line of a recording is `{"t": ms_after_start, "event": name, "data": payload}`.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.events import EventBus, bus
from app.shock.models import REPLAY_NOTE, ShockView
from app.shock.presets import SHOCK_FIXTURES

REPLAY_DIR = SHOCK_FIXTURES / "replay"


@dataclass(frozen=True)
class Recorded:
    """One recorded event and when it was sent, in ms after the start."""

    t: int
    event: str
    data: dict[str, Any]


def recording(preset: str, folder: Path | None = None) -> list[Recorded]:
    """The recorded events for `preset`, in time order. Raises KeyError when there is no recording."""
    path = (folder or REPLAY_DIR) / f"{preset}.jsonl"
    if not preset.isidentifier() or not path.is_file():
        raise KeyError(preset)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return sorted((Recorded(int(r["t"]), str(r["event"]), dict(r["data"])) for r in rows), key=lambda r: r.t)


def relabel(data: dict[str, Any], shock_id: str) -> ShockView:
    """The recorded result under this replay's id, with the replay banner set."""
    view = ShockView.model_validate(data)
    item = view.item.model_copy(update={"shock_id": shock_id})
    return view.model_copy(update={"id": shock_id, "item": item, "replay_note": REPLAY_NOTE})


async def play(
    shock_id: str, events: list[Recorded], *, channel: EventBus = bus, speed: float = 1.0
) -> ShockView | None:
    """Send `events` under `shock_id` with their recorded spacing (`speed` > 1 plays faster), then close.

    Returns the relabelled result from the `done` event, or None if the recording has none.
    """
    started = time.monotonic()
    result: ShockView | None = None
    try:
        for rec in events:
            wait = rec.t / 1000 / speed - (time.monotonic() - started)
            if wait > 0:
                await asyncio.sleep(wait)
            if rec.event == "done":
                result = relabel(rec.data, shock_id)
                channel.emit(shock_id, "done", result.model_dump(mode="json"))
            else:
                channel.emit(shock_id, rec.event, rec.data)
    finally:
        channel.close(shock_id)
    return result
