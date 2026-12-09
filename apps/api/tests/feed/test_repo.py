"""The feed table: ids, filters (comma lists), counts and caught-today."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import datetime

import pytest

from app.domain.models import FeedItem, Trust
from app.feed import repo
from app.store.db import session

NOW = datetime.fromisoformat("2026-12-09T15:00:00+05:30")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    with session() as c:
        yield c


def item(trust: Trust, received: str, tickers: list[str] | None = None) -> FeedItem:
    return FeedItem(
        id="",
        received_at=received,
        origin="user",
        title=f"{trust} item",
        body_preview="",
        trust=trust,
        tickers=tickers or [],
    )


def fill(conn: sqlite3.Connection) -> None:
    rows = [
        item("verified", "2026-12-09T09:00:00+05:30", ["HDFCBANK"]),
        item("unverified", "2026-12-09T10:00:00+05:30", ["HDFCBANK", "TCS"]),
        item("rejected", "2026-12-09T11:00:00+05:30", ["RELIANCE"]),
        item("rejected", "2026-12-08T23:59:00+05:30", ["TCS"]),
        item("injection", "2026-12-09T00:30:00+05:30", ["TCS"]),
    ]
    for n, row in enumerate(rows):
        repo.insert(conn, row, f"sha{n}")


def test_insert_allocates_ids_and_hides_the_hash(conn: sqlite3.Connection) -> None:
    first = repo.insert(conn, item("verified", "2026-12-09T09:00:00+05:30"), "abc")
    second = repo.insert(conn, item("rejected", "2026-12-09T09:01:00+05:30"), "def")
    assert (first.id, second.id) == ("fd_0001", "fd_0002")
    assert repo.find_by_sha(conn, "abc") == first
    assert repo.find_by_sha(conn, "nope") is None
    assert "sha256" not in first.model_dump()


def test_list_is_newest_first_with_a_limit(conn: sqlite3.Connection) -> None:
    fill(conn)
    titles = [i.received_at[11:16] for i in repo.list_items(conn, limit=3)]
    assert titles == ["11:00", "10:00", "09:00"]


def test_trust_filter_takes_a_list(conn: sqlite3.Connection) -> None:
    fill(conn)
    found = repo.list_items(conn, trusts=["rejected", "injection"])
    assert sorted(i.trust for i in found) == ["injection", "rejected", "rejected"]


def test_ticker_filter_matches_any_named_stock(conn: sqlite3.Connection) -> None:
    fill(conn)
    assert len(repo.list_items(conn, tickers=["TCS"])) == 3
    assert len(repo.list_items(conn, tickers=["RELIANCE", "HDFCBANK"])) == 3
    assert [i.trust for i in repo.list_items(conn, trusts=["unverified"], tickers=["TCS"])] == ["unverified"]


def test_filter_values_are_bound_not_interpolated(conn: sqlite3.Connection) -> None:
    fill(conn)
    assert repo.list_items(conn, tickers=["TCS') OR 1=1 --"]) == []


def test_counts_cover_every_trust(conn: sqlite3.Connection) -> None:
    assert repo.counts(conn) == {"verified": 0, "unverified": 0, "rejected": 0, "injection": 0}
    fill(conn)
    assert repo.counts(conn) == {"verified": 1, "unverified": 1, "rejected": 2, "injection": 1}


def test_caught_today_counts_fakes_and_tricks_since_ist_midnight(conn: sqlite3.Connection) -> None:
    fill(conn)
    assert repo.caught_today(conn, NOW) == 2  # yesterday's 23:59 fake does not count
    assert repo.caught_today(conn, datetime.fromisoformat("2026-12-09T09:00:00+00:00")) == 2


def test_is_empty(conn: sqlite3.Connection) -> None:
    assert repo.is_empty(conn)
    fill(conn)
    assert not repo.is_empty(conn)
