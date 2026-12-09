"""In-memory event bus for live runs and Market Shock checks, keyed by run or shock id.

Producers `emit(key, event, data)`; consumers `subscribe(key)` and get the full history first, then live
events in order, until `close(key)`. Each subscriber has its own queue, so a slow reader never blocks
the producer or other readers. A late subscriber (page reload, second tab) still sees every event.

This is process-local on purpose (one Render instance). HTTP framing lives in `app.api.sse`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Event:
    """One server-sent event: a name (`step`, `turn`, `done`, ...) and its JSON-able payload."""

    event: str
    data: Any


@dataclass
class _Channel:
    history: list[Event] = field(default_factory=list)
    subscribers: list[asyncio.Queue[Event | None]] = field(default_factory=list)
    closed: bool = False


class EventBus:
    """History-replaying pub/sub. `None` on a subscriber's queue means the channel closed."""

    def __init__(self) -> None:
        self._channels: dict[str, _Channel] = {}

    def _channel(self, key: str) -> _Channel:
        return self._channels.setdefault(key, _Channel())

    def emit(self, key: str, event: str, data: Any) -> None:
        """Record an event and hand it to every live subscriber. Ignored after `close(key)`."""
        channel = self._channel(key)
        if channel.closed:
            return
        item = Event(event, data)
        channel.history.append(item)
        for queue in channel.subscribers:
            queue.put_nowait(item)

    def history(self, key: str) -> list[Event]:
        """Every event emitted under `key` so far (a copy)."""
        channel = self._channels.get(key)
        return list(channel.history) if channel else []

    def is_closed(self, key: str) -> bool:
        """True once `close(key)` ran."""
        channel = self._channels.get(key)
        return bool(channel and channel.closed)

    async def subscribe(self, key: str) -> AsyncGenerator[Event]:
        """Yield the history, then live events, until the channel closes."""
        channel = self._channel(key)
        queue: asyncio.Queue[Event | None] = asyncio.Queue()
        for past in channel.history:
            queue.put_nowait(past)
        if channel.closed:
            queue.put_nowait(None)
        else:
            channel.subscribers.append(queue)
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            if queue in channel.subscribers:
                channel.subscribers.remove(queue)

    def close(self, key: str, on_close: Callable[[list[Event]], None] | None = None) -> None:
        """End the channel: subscribers finish after the events already queued.

        `on_close(history)` runs once, e.g. to persist the events. The history is kept for late readers.
        """
        channel = self._channel(key)
        if channel.closed:
            return
        channel.closed = True
        for queue in channel.subscribers:
            queue.put_nowait(None)
        channel.subscribers.clear()
        if on_close is not None:
            on_close(list(channel.history))

    def forget(self, key: str) -> None:
        """Drop a closed channel's history to free memory."""
        if self.is_closed(key):
            del self._channels[key]


bus = EventBus()  # the process-wide bus used by the runs and shock services
