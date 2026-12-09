"""Helpers for the Market Shock tests (#17): an isolated shock environment and a submit-and-wait helper.

`isolate()` gives each test a fresh event bus, a temp quarantine folder and no running shock, so ids
like `shk_0001` from an earlier test never collide. Free-form input is checked against `live` (patched
`evidence.live_evidence`), so no test reaches the network.
"""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from app.core.events import Event, EventBus
from app.feed import evidence
from app.guardrails.trust_ladder import Claim, Evidence
from app.services import shock as service
from app.shock import store
from app.shock.models import ShockView, Submitted
from app.store.db import session


@dataclass
class LiveEvidence:
    """What free-form checks are given, and every claim they were asked about."""

    evidence: Evidence = field(default_factory=Evidence)
    claims: list[Claim] = field(default_factory=list)
    error: Exception | None = None  # raised instead, to test a failure mid-run

    def __call__(self, claim: Claim, *, mirror_hosts: Any = ()) -> Evidence:
        self.claims.append(claim)
        if self.error is not None:
            raise self.error
        return self.evidence


class Upload:
    """A minimal UploadFile stand-in: a name, a content type and bytes read in chunks."""

    def __init__(self, filename: str | None, data: bytes, content_type: str | None = "application/pdf") -> None:
        self.filename = filename
        self.content_type = content_type
        self._data = data

    async def read(self, size: int = -1) -> bytes:
        chunk, self._data = (self._data, b"") if size < 0 else (self._data[:size], self._data[size:])
        return chunk


@dataclass
class ShockEnv:
    """The isolated pieces a shock test reads back."""

    bus: EventBus
    quarantine: Path
    live: LiveEvidence


def isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ShockEnv:
    """Fresh bus, temp quarantine folder, patched live evidence, no running shock or replay."""
    bus = EventBus()
    live = LiveEvidence()
    monkeypatch.setattr(service, "bus", bus)
    monkeypatch.setattr(store, "QUARANTINE_DIR", tmp_path / "quarantine")
    monkeypatch.setattr(evidence, "live_evidence", live)
    service.reset()
    return ShockEnv(bus=bus, quarantine=tmp_path / "quarantine", live=live)


async def submit_and_wait(form: service.ShockInput) -> tuple[Submitted, int]:
    """Submit and wait for the started shock (or replay) to finish."""
    body, status = await service.submit(form)
    while service._tasks:
        await asyncio.gather(*list(service._tasks))
    return body, status


def run(form: service.ShockInput) -> tuple[Submitted, int]:
    """`submit_and_wait` from sync test code."""
    return asyncio.run(submit_and_wait(form))


def done_result(events: list[Event]) -> ShockView:
    """The `done` event's result."""
    [done] = [e for e in events if e.event == "done"]
    return ShockView.model_validate(done.data)


def steps(events: list[Event]) -> list[tuple[str, str]]:
    """(step, state) for every `step` event, in order."""
    return [(e.data["step"], e.data["state"]) for e in events if e.event == "step"]


def checks(events: list[Event], step: str) -> dict[str, list[str]]:
    """Each check key of `step` with the states it went through."""
    found: dict[str, list[str]] = {}
    for e in events:
        if e.event == "check" and e.data["step"] == step:
            found.setdefault(e.data["key"], []).append(e.data["state"])
    return found


def count(sql: str, *params: object) -> int:
    """One integer from the test database."""
    with session() as conn:
        row: sqlite3.Row = conn.execute(sql, params).fetchone()
    return int(row[0])
