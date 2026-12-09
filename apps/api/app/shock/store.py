"""Rows a shock owns: `shocks`, its `runs(kind="shock")` row and its `feed` row; sha256 dedupe; quarantine.

Every function takes an open connection, so the service owns the transaction. All SQL is static and
parameterised. A shock's feed row is written at `received` (trust "unverified", "Being checked now")
and rewritten after `scan` or `verify` with the final verdict, so `GET /api/shock/{id}` always has an item.

Dedupe (market-shock.md §6): the same content (same sha256) submitted as a shock again returns the
earlier `shock_id`. Only feed rows that belong to a shock count, so a seeded sample with the same text
does not stop a preset from running once.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.events import Event
from app.domain.models import FeedItem, RunShock, Unchanged
from app.feed import repo as feed_repo
from app.shock.models import ShockView
from app.store import ledger

QUARANTINE_DIR = Path(__file__).resolve().parents[1] / "store" / "quarantine"
_SHA_HEX = frozenset("0123456789abcdef")


@dataclass(frozen=True)
class Opened:
    """The ids created at `received`."""

    shock_id: str
    feed_id: str
    run_id: int


@dataclass(frozen=True)
class ShockRow:
    """A stored shock: its status, the result once done, the events so far and its feed item."""

    id: str
    feed_id: str | None
    status: str
    result: ShockView | None
    events: list[Event]
    item: FeedItem | None


def find_by_sha(conn: sqlite3.Connection, sha256: str) -> str | None:
    """The id of an earlier shock with the same content hash, if any."""
    row = conn.execute(
        "SELECT s.id FROM shocks s JOIN feed f ON f.id = s.feed_id"
        " WHERE json_extract(f.json, '$.sha256') = ? ORDER BY s.id LIMIT 1",
        (sha256,),
    ).fetchone()
    return str(row["id"]) if row else None


def full_run_active(conn: sqlite3.Connection) -> bool:
    """True while a full 40-stock run is queued or writing forecasts (409 `run_in_progress`)."""
    row = conn.execute("SELECT 1 FROM runs WHERE kind = 'full' AND status IN ('queued', 'running') LIMIT 1").fetchone()
    return row is not None


def _run_shock_json(shock_id: str, title: str) -> str:
    return RunShock(id=shock_id, title=title, outcome="held", stocks_rethought=0).model_dump_json()


def open_shock(conn: sqlite3.Connection, item: FeedItem, sha256: str, started_at: datetime) -> Opened:
    """Create the run, shock and feed rows for a new item. `item.shock_id` is set to the new id."""
    llm = get_settings().llm
    cursor = conn.execute(
        "INSERT INTO runs (kind, status, started_at, resolves_on, model_json) VALUES ('shock', 'running', ?, ?, ?)",
        (
            ledger.ist_iso(started_at),
            ledger.resolves_on(started_at).isoformat(),
            json.dumps({"provider": llm.provider, "model": llm.model_cheap or llm.model}),
        ),
    )
    run_id = int(cursor.lastrowid or 0)
    cursor = conn.execute(
        "INSERT INTO shocks (id, status)"
        " SELECT 'shk_' || printf('%04d', COALESCE(MAX(CAST(substr(id, 5) AS INTEGER)), 0) + 1), 'running' FROM shocks"
    )
    shock_id = str(conn.execute("SELECT id FROM shocks WHERE rowid = ?", (cursor.lastrowid,)).fetchone()["id"])
    stored = feed_repo.insert(conn, item.model_copy(update={"shock_id": shock_id}), sha256)
    conn.execute("UPDATE shocks SET feed_id = ? WHERE id = ?", (stored.id, shock_id))
    conn.execute("UPDATE runs SET shock_json = ? WHERE id = ?", (_run_shock_json(shock_id, item.title), run_id))
    return Opened(shock_id=shock_id, feed_id=stored.id, run_id=run_id)


def update_item(conn: sqlite3.Connection, item: FeedItem) -> None:
    """Rewrite the shock's feed row with the verdict so far (the stored sha256 is kept)."""
    row = conn.execute("SELECT json FROM feed WHERE id = ?", (item.id,)).fetchone()
    if row is None:
        return
    sha = json.loads(row["json"]).get(feed_repo.SHA_KEY)
    payload = {**item.model_dump(), feed_repo.SHA_KEY: sha}
    conn.execute("UPDATE feed SET trust = ?, json = ? WHERE id = ?", (item.trust, json.dumps(payload), item.id))


def _events_json(events: Sequence[Event]) -> str:
    """The event list as JSON. Shock events are emitted as JSON-ready dicts (`ShockContext.emit`)."""
    return json.dumps([{"event": e.event, "data": e.data} for e in events], ensure_ascii=False)


def finish(
    conn: sqlite3.Connection,
    run_id: int,
    result: ShockView,
    events: Sequence[Event],
    stocks_rethought: int = 0,
) -> None:
    """Store the result and event list, close the run with its cost and the run log's shock summary."""
    conn.execute(
        "UPDATE shocks SET status = ?, result_json = ?, events_json = ? WHERE id = ?",
        (result.status, result.model_dump_json(), _events_json(events), result.id),
    )
    summary = RunShock(
        id=result.id,
        title=result.item.title,
        outcome=result.outcome,
        stopped_at=result.stopped_at,
        stocks_rethought=stocks_rethought,
    )
    conn.execute(
        "UPDATE runs SET status = ?, committed_at = ?, cost_json = ?, shock_json = ? WHERE id = ?",
        (
            "failed" if result.status == "failed" else "done",
            ledger.ist_iso(datetime.now().astimezone()),
            result.cost.model_dump_json(),
            summary.model_dump_json(),
            run_id,
        ),
    )


def _events(raw: str | None) -> list[Event]:
    return [Event(str(e["event"]), e["data"]) for e in json.loads(raw)] if raw else []


def get(conn: sqlite3.Connection, shock_id: str) -> ShockRow | None:
    """The stored shock with its feed item, or None for an unknown id."""
    row = conn.execute(
        "SELECT s.id, s.feed_id, s.status, s.result_json, s.events_json, f.json AS feed_json"
        " FROM shocks s LEFT JOIN feed f ON f.id = s.feed_id WHERE s.id = ?",
        (shock_id,),
    ).fetchone()
    if row is None:
        return None
    item = None
    if row["feed_json"]:
        data = json.loads(row["feed_json"])
        data.pop(feed_repo.SHA_KEY, None)
        item = FeedItem.model_validate({**data, "id": row["feed_id"]})
    return ShockRow(
        id=row["id"],
        feed_id=row["feed_id"],
        status=row["status"],
        result=ShockView.model_validate_json(row["result_json"]) if row["result_json"] else None,
        events=_events(row["events_json"]),
        item=item,
    )


def unchanged(conn: sqlite3.Connection, tickers: Sequence[str]) -> list[Unchanged]:
    """The current chance for each named stock, in the item's order. Stocks with no forecast yet are left out."""
    current = {f.ticker: f.p_yes for f in ledger.current_forecasts(conn)}
    return [Unchanged(ticker=t, p_yes=current[t]) for t in tickers if t in current]


def quarantine(sha256: str, data: bytes) -> Path:
    """Move the raw bytes aside as `{sha256}.bin`. The name is our hash, never the uploaded file name."""
    if len(sha256) != 64 or not set(sha256) <= _SHA_HEX:
        raise ValueError("quarantine needs a sha256 hex digest")
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    path = QUARANTINE_DIR / f"{sha256}.bin"
    path.write_bytes(data)
    return path
