"""Health of each external data source, for `GET /health` (`data_sources`, api-contract.md "Additions").

Fetchers call `record(key, label, status, note)` after each attempt; `snapshot()` lists the latest state
of every source seen since start-up. In memory only: a restart starts empty until fetchers run again.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

Status = Literal["ok", "stale", "fixture", "down"]


@dataclass(frozen=True)
class SourceStatus:
    """One row of `/health.data_sources`. `last_fetched_at` is the last time data actually arrived."""

    key: str
    label: str
    last_fetched_at: str | None
    status: Status
    note: str | None


_sources: dict[str, SourceStatus] = {}


def record(key: str, label: str, status: Status, note: str | None = None) -> SourceStatus:
    """Store the latest status for `key`. Only `ok` (fresh data arrived) moves `last_fetched_at`."""
    previous = _sources.get(key)
    if status == "ok":
        fetched_at: str | None = datetime.now(UTC).isoformat(timespec="seconds")
    else:
        fetched_at = previous.last_fetched_at if previous else None
    entry = SourceStatus(key=key, label=label, last_fetched_at=fetched_at, status=status, note=note)
    _sources[key] = entry
    return entry


def snapshot() -> list[SourceStatus]:
    """Every recorded source, sorted by key (stable output for the health check)."""
    return [_sources[k] for k in sorted(_sources)]


def reset() -> None:
    """Forget every source (tests)."""
    _sources.clear()
