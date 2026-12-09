"""app/api/sse.py: SSE framing over the event bus, heartbeats, end after `done`."""

from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.sse import HEARTBEAT_FRAME, format_frame, sse_frames, sse_stream
from app.core.events import Event, EventBus


class Step(BaseModel):
    ticker: str
    state: str


def _app(bus: EventBus) -> FastAPI:
    app = FastAPI()

    @app.get("/events/{key}")
    async def events(key: str) -> StreamingResponse:
        return sse_stream(key, bus)

    return app


def test_frames_are_event_and_json_data() -> None:
    assert format_frame(Event("step", {"stage": "research", "n": 1})) == (
        'event: step\ndata: {"stage": "research", "n": 1}\n\n'
    )


def test_models_and_hindi_are_serialised_as_json() -> None:
    assert format_frame(Event("turn", Step(ticker="TCS", state="typing"))) == (
        'event: turn\ndata: {"ticker": "TCS", "state": "typing"}\n\n'
    )
    assert "संभावना" in format_frame(Event("x", {"text": "संभावना"}))


def test_newlines_in_data_cannot_break_the_framing() -> None:
    frame = format_frame(Event("x", {"text": "line one\n\nevent: fake"}))
    assert frame.count("\n\n") == 1
    assert "\nevent: fake" not in frame


def test_stream_replays_history_and_closes_after_done() -> None:
    bus = EventBus()
    bus.emit("r1", "step", {"n": 1})
    bus.emit("r1", "done", {"status": "done"})
    bus.emit("r1", "step", {"n": "after done"})  # never sent: the stream ends at `done`
    with TestClient(_app(bus)) as client, client.stream("GET", "/events/r1") as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/event-stream")
        assert res.headers["cache-control"] == "no-cache"
        body = "".join(res.iter_text())
    assert body == 'event: step\ndata: {"n": 1}\n\nevent: done\ndata: {"status": "done"}\n\n'


def test_stream_ends_when_the_bus_closes_without_done() -> None:
    bus = EventBus()
    bus.emit("s1", "check", {"key": "hidden_text"})
    bus.close("s1")
    with TestClient(_app(bus)) as client, client.stream("GET", "/events/s1") as res:
        body = "".join(res.iter_text())
    assert body == 'event: check\ndata: {"key": "hidden_text"}\n\n'


def test_heartbeat_while_idle_then_live_events() -> None:
    async def scenario() -> list[str]:
        bus = EventBus()
        frames: list[str] = []

        async def read() -> None:
            async for frame in sse_frames("k", bus, heartbeat_s=0.01):
                frames.append(frame)

        reader = asyncio.create_task(read())
        await asyncio.sleep(0.05)
        bus.emit("k", "done", {})
        await asyncio.wait_for(reader, timeout=1)
        return frames

    frames = asyncio.run(scenario())
    assert frames[0] == HEARTBEAT_FRAME == ": heartbeat\n\n"
    assert frames[-1] == "event: done\ndata: {}\n\n"


def test_reader_that_disconnects_mid_wait_is_cleaned_up() -> None:
    async def scenario() -> int:
        bus = EventBus()
        frames = sse_frames("k", bus, heartbeat_s=0.01)
        assert await anext(frames) == HEARTBEAT_FRAME
        await frames.aclose()  # client went away while a read was pending
        return len(bus._channels["k"].subscribers)

    assert asyncio.run(scenario()) == 0
