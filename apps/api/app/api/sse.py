"""Server-sent events over the event bus. A helper module: it has no `router`, so discovery skips it.

    @router.get("/api/runs/{run_id}/events")
    async def events(run_id: int) -> StreamingResponse:
        return sse_stream(str(run_id))

Frames are `event: <name>\\ndata: <json>\\n\\n`. A comment line (`: heartbeat`) goes out every 15 s so
proxies keep the connection open. The stream ends after the `done` event, or when the bus closes the key.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator
from typing import Any

from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.events import Event, EventBus, bus

HEARTBEAT_S = 15.0  # design/dost/api-contract.md: SSE heartbeat
HEARTBEAT_FRAME = ": heartbeat\n\n"
DONE_EVENT = "done"


def _jsonable(data: Any) -> Any:
    return data.model_dump(mode="json", by_alias=True) if isinstance(data, BaseModel) else data


def format_frame(event: Event) -> str:
    """One SSE frame. JSON keeps non-ASCII (Hindi) as is; newlines inside strings are escaped by JSON."""
    return f"event: {event.event}\ndata: {json.dumps(_jsonable(event.data), ensure_ascii=False)}\n\n"


async def sse_frames(key: str, events: EventBus = bus, heartbeat_s: float = HEARTBEAT_S) -> AsyncGenerator[str]:
    """History then live frames for `key`, with heartbeats while idle; stops after `done` or close."""
    source = events.subscribe(key)
    pending: asyncio.Task[Event] | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(anext(source))
            done, _ = await asyncio.wait({pending}, timeout=heartbeat_s)
            if not done:
                yield HEARTBEAT_FRAME
                continue
            task, pending = pending, None
            try:
                event = task.result()
            except StopAsyncIteration:
                return
            yield format_frame(event)
            if event.event == DONE_EVENT:
                return
    finally:
        if pending is not None:  # the client left while a read was waiting: stop that read first
            pending.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pending
        await source.aclose()


def sse_stream(key: str, events: EventBus = bus, heartbeat_s: float = HEARTBEAT_S) -> StreamingResponse:
    """A `text/event-stream` response for `key` (no caching, no proxy buffering)."""
    return StreamingResponse(
        sse_frames(key, events, heartbeat_s),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
