"""app/shock/store.py and models.py: edge cases the end-to-end runs do not reach."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.models import FeedItem
from app.shock import store
from app.shock.models import StepEvent, step_event
from app.store.db import session


def test_step_events_send_tickers_only_when_given() -> None:
    assert "tickers" not in step_event("scan", "active").model_dump()
    with_tickers = StepEvent(step="research", state="active", title="Reading fresh sources", tickers=["TCS"])
    assert with_tickers.model_dump()["tickers"] == ["TCS"]
    assert step_event("scan", "done", "No hidden text found", 140).model_dump() == {
        "step": "scan",
        "state": "done",
        "title": "Scanning for tricks",
        "detail": "No hidden text found",
        "ms": 140,
    }


def test_updating_a_missing_feed_row_changes_nothing() -> None:
    item = FeedItem(
        id="fd_9999",
        received_at="2026-12-10T10:00:00+05:30",
        origin="user",
        title="x",
        body_preview="",
        trust="rejected",
    )
    with session() as conn:
        store.update_item(conn, item)
        assert conn.execute("SELECT COUNT(*) FROM feed").fetchone()[0] == 0


@pytest.mark.parametrize("sha", ["../../etc/passwd", "a" * 63, "G" * 64, ""])
def test_quarantine_names_are_our_hash_only(sha: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "quarantine"
    monkeypatch.setattr(store, "QUARANTINE_DIR", folder)
    with pytest.raises(ValueError, match="sha256"):
        store.quarantine(sha, b"data")
    assert not folder.exists()


def test_unknown_shock_reads_as_none() -> None:
    with session() as conn:
        assert store.get(conn, "shk_0001") is None
        assert store.find_by_sha(conn, "0" * 64) is None
        assert store.unchanged(conn, ["TCS"]) == []
