"""The `feed` table: one row per item, the contract `FeedItem` kept as JSON next to the columns we filter on.

Every function takes an open connection so the service owns the transaction. All SQL is static and
parameterised: filter lists are bound as one JSON array each and expanded with `json_each`, never interpolated.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import get_args

from app.data.universe import IST
from app.domain.models import FeedItem, Trust

TRUSTS: tuple[Trust, ...] = get_args(Trust)
CAUGHT: tuple[Trust, ...] = ("rejected", "injection")  # what "caught today" counts
SHA_KEY = "sha256"  # stored inside the row's JSON (the table has no column for it), never returned


def _row_item(row: sqlite3.Row) -> FeedItem:
    data = json.loads(row["json"])
    data.pop(SHA_KEY, None)
    return FeedItem.model_validate({**data, "id": row["id"]})


def insert(conn: sqlite3.Connection, item: FeedItem, sha256: str) -> FeedItem:
    """Store `item` under the next free `fd_NNNN` id (allocated in the same statement) and return it with that id."""
    cursor = conn.execute(
        "INSERT INTO feed (id, received_at, origin, trust, json)"
        " SELECT 'fd_' || printf('%04d', COALESCE(MAX(CAST(substr(id, 4) AS INTEGER)), 0) + 1), ?, ?, ?, ?"
        " FROM feed",
        (item.received_at, item.origin, item.trust, json.dumps({**item.model_dump(), SHA_KEY: sha256})),
    )
    row = conn.execute("SELECT id, json FROM feed WHERE rowid = ?", (cursor.lastrowid,)).fetchone()
    return _row_item(row)


def find_by_sha(conn: sqlite3.Connection, sha256: str) -> FeedItem | None:
    """The item stored earlier with the same content hash, if any (the same item is never counted twice)."""
    row = conn.execute("SELECT id, json FROM feed WHERE json_extract(json, '$.sha256') = ?", (sha256,)).fetchone()
    return _row_item(row) if row else None


# One static statement: each filter is a JSON array bound as a parameter (NULL means "no filter").
_LIST_SQL = (
    "SELECT id, json FROM feed"
    " WHERE (?1 IS NULL OR trust IN (SELECT value FROM json_each(?1)))"
    " AND (?2 IS NULL OR EXISTS (SELECT 1 FROM json_each(feed.json, '$.tickers') t"
    " WHERE t.value IN (SELECT value FROM json_each(?2))))"
    " ORDER BY received_at DESC, id DESC LIMIT ?3"
)


def list_items(
    conn: sqlite3.Connection,
    *,
    trusts: Sequence[Trust] = (),
    tickers: Sequence[str] = (),
    limit: int = 50,
) -> list[FeedItem]:
    """Newest first. `trusts` and `tickers` are OR-lists (empty means no filter on that field)."""
    params = (json.dumps(list(trusts)) if trusts else None, json.dumps(list(tickers)) if tickers else None, limit)
    return [_row_item(r) for r in conn.execute(_LIST_SQL, params).fetchall()]


def counts(conn: sqlite3.Connection) -> dict[Trust, int]:
    """Items per trust value over the whole feed, every value present (0 when none)."""
    found = {r["trust"]: r["n"] for r in conn.execute("SELECT trust, COUNT(*) AS n FROM feed GROUP BY trust")}
    return {t: int(found.get(t, 0)) for t in TRUSTS}


def caught_today(conn: sqlite3.Connection, now: datetime) -> int:
    """Fakes and tricks (rejected + injection) received since midnight IST of `now`."""
    start = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    rows = conn.execute(
        "SELECT received_at FROM feed WHERE trust IN (SELECT value FROM json_each(?))", (json.dumps(CAUGHT),)
    ).fetchall()
    return sum(1 for r in rows if start <= datetime.fromisoformat(r["received_at"]) < end)


def is_empty(conn: sqlite3.Connection) -> bool:
    """True when the feed has no rows at all."""
    return conn.execute("SELECT 1 FROM feed LIMIT 1").fetchone() is None
