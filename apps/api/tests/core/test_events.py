"""app/core/events.py: history replay, live fan-out, close."""

from __future__ import annotations

import asyncio

from app.core.events import Event, EventBus


async def _collect(bus: EventBus, key: str) -> list[Event]:
    return [e async for e in bus.subscribe(key)]


def test_late_subscriber_gets_history_then_live_in_order() -> None:
    async def scenario() -> list[Event]:
        bus = EventBus()
        bus.emit("r1", "step", {"n": 1})
        bus.emit("r1", "step", {"n": 2})
        reader = asyncio.create_task(_collect(bus, "r1"))
        await asyncio.sleep(0)  # the reader subscribes and drains the history
        bus.emit("r1", "step", {"n": 3})
        bus.emit("r1", "done", {})
        bus.close("r1")
        return await reader

    events = asyncio.run(scenario())
    assert [(e.event, e.data) for e in events] == [
        ("step", {"n": 1}),
        ("step", {"n": 2}),
        ("step", {"n": 3}),
        ("done", {}),
    ]


def test_two_subscribers_both_get_everything() -> None:
    async def scenario() -> tuple[list[Event], list[Event]]:
        bus = EventBus()
        first = asyncio.create_task(_collect(bus, "k"))
        await asyncio.sleep(0)
        bus.emit("k", "a", 1)
        second = asyncio.create_task(_collect(bus, "k"))
        await asyncio.sleep(0)
        bus.emit("k", "b", 2)
        bus.close("k")
        return await first, await second

    one, two = asyncio.run(scenario())
    assert [e.event for e in one] == [e.event for e in two] == ["a", "b"]


def test_subscribing_after_close_replays_and_ends() -> None:
    bus = EventBus()
    bus.emit("k", "a", 1)
    bus.close("k")
    assert [e.event for e in asyncio.run(_collect(bus, "k"))] == ["a"]


def test_emit_after_close_is_ignored_and_close_is_idempotent() -> None:
    bus = EventBus()
    closed_with: list[list[Event]] = []
    bus.emit("k", "a", 1)
    bus.close("k", on_close=closed_with.append)
    bus.close("k", on_close=closed_with.append)
    bus.emit("k", "late", 2)
    assert [e.event for e in bus.history("k")] == ["a"]
    assert len(closed_with) == 1
    assert [e.event for e in closed_with[0]] == ["a"]
    assert bus.is_closed("k")


def test_keys_are_independent() -> None:
    bus = EventBus()
    bus.emit("run-1", "a", 1)
    bus.emit("shock-1", "b", 2)
    assert [e.event for e in bus.history("run-1")] == ["a"]
    assert bus.history("never") == []
    assert not bus.is_closed("never")


def test_subscriber_is_removed_when_it_stops_reading() -> None:
    async def scenario() -> int:
        bus = EventBus()
        bus.emit("k", "a", 1)
        stream = bus.subscribe("k")
        assert (await anext(stream)).event == "a"
        await stream.aclose()
        bus.emit("k", "b", 2)  # must not fail or queue for the gone reader
        return len(bus._channels["k"].subscribers)

    assert asyncio.run(scenario()) == 0


def test_forget_drops_only_closed_channels() -> None:
    bus = EventBus()
    bus.emit("open", "a", 1)
    bus.emit("done", "a", 1)
    bus.close("done")
    bus.forget("open")
    bus.forget("done")
    assert bus.history("open") != []
    assert bus.history("done") == []
