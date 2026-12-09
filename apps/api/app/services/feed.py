"""The feed use cases behind GET /api/feed, and the ingest entry points Market Shock (#17) calls.

This layer composes the domain pieces (`app.feed.ingest`, `app.feed.evidence`, `app.feed.repo`), owns the
database transactions and turns failures into contract `ApiError`s. Routers only parse and return.

Saved evidence is chosen here and only here: a preset name or a seeded sample reads saved copies,
everything else is checked live.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import ApiError
from app.data import universe
from app.data.fetch import FIXTURES_DIR
from app.data.universe import IST
from app.domain.models import FeedItem, Trust
from app.feed import evidence, repo
from app.feed.ingest import ItemTooLargeError, RawItem, ingest
from app.guardrails.trust_ladder import Claim, Evidence, TrustResult
from app.store.db import session

SEED_FILE = Path(__file__).resolve().parents[1] / "store" / "seed_feed.json"
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MAX_FILTER_VALUES = 10
TRUSTS: tuple[Trust, ...] = get_args(Trust)

_seed_lock = threading.Lock()


class FeedPage(BaseModel):
    """GET /api/feed (api-contract §12): items, per-trust counts over the whole feed, fakes caught today."""

    items: list[FeedItem]
    counts: dict[Trust, int]
    caught_today: int


# ---------- input parsing ----------


def _split(raw: str | None) -> list[str]:
    values = [v.strip() for v in (raw or "").split(",") if v.strip()]
    if len(values) > MAX_FILTER_VALUES:
        raise ApiError(422, "bad_filter", f"Use at most {MAX_FILTER_VALUES} values in one filter.")
    return values


def parse_trusts(raw: str | None) -> list[Trust]:
    """`"rejected,injection"` gives both; an unknown value is a 422 that lists the allowed ones."""
    values = [v.lower() for v in _split(raw)]
    unknown = [v for v in values if v not in TRUSTS]
    if unknown:
        raise ApiError(422, "bad_filter", f"Unknown trust value. Use any of: {', '.join(TRUSTS)}.")
    return [t for t in TRUSTS if t in values]


def parse_tickers(raw: str | None) -> list[str]:
    """Comma list of universe tickers (case-insensitive); a ticker outside the 40 is a 404 `unknown_ticker`."""
    values = [v.upper() for v in _split(raw)]
    unknown = [v for v in values if v not in universe.TICKERS]
    if unknown:
        raise ApiError(404, "unknown_ticker", "That stock is not one of the 40 we follow.")
    return values


# ---------- reading ----------


def get_feed(trust: str | None = None, ticker: str | None = None, limit: int = DEFAULT_LIMIT) -> FeedPage:
    """The feed, newest first, with filters; an empty feed is first filled with the 6 seeded samples."""
    trusts, tickers = parse_trusts(trust), parse_tickers(ticker)
    ensure_seeded()
    with session() as conn:
        return FeedPage(
            items=repo.list_items(conn, trusts=trusts, tickers=tickers, limit=max(1, min(limit, MAX_LIMIT))),
            counts=repo.counts(conn),
            caught_today=repo.caught_today(conn, datetime.now(IST)),
        )


# ---------- writing ----------


def _store(raw: RawItem, gather: evidence.Gatherer) -> tuple[FeedItem, TrustResult | None]:
    """One item, one transaction. A verified source is written first, on its own connection."""
    try:
        with session() as conn:
            return ingest(raw, conn=conn, gather=gather, mirror_hosts=get_settings().official_mirror_hosts)
    except ItemTooLargeError as exc:
        status, code = (413, "file_too_large") if exc.field == "file" else (422, "too_long")
        raise ApiError(status, code, str(exc)) from exc


def ingest_live(raw: RawItem) -> tuple[FeedItem, TrustResult | None]:
    """Ingest real input (pasted text, a link, an upload, a fetched feed item): evidence is always gathered live."""
    mirrors = get_settings().official_mirror_hosts

    def gather(claim: Claim) -> Evidence:
        return evidence.live_evidence(claim, mirror_hosts=mirrors)

    return _store(raw, gather)


def ingest_preset(name: str, received_at: datetime, shock_id: str | None = None) -> tuple[FeedItem, TrustResult | None]:
    """Ingest a preset's sample item, checked against its saved copies (the only path that reads them)."""
    try:
        preset = evidence.load_preset(name)
    except KeyError as exc:
        raise ApiError(422, "unknown_preset", f"Unknown sample. Use one of: {', '.join(evidence.PRESETS)}.") from exc
    raw = RawItem(
        origin=preset.origin,
        title=preset.title,
        body=preset.body,
        url=preset.url,
        claimed_source=preset.claimed_source,
        received_at=received_at,
        shock_id=shock_id,
    )
    return _store(raw, _saved(preset.evidence))


# ---------- seeding ----------


def _saved(copies: Evidence) -> evidence.Gatherer:
    """A gatherer that returns these saved copies, whatever the claim."""

    def gather(_claim: Claim) -> Evidence:
        return copies

    return gather


def _fixture_bytes(relative: str) -> bytes:
    path = (FIXTURES_DIR / relative).resolve()
    if not path.is_relative_to(FIXTURES_DIR.resolve()):
        raise ValueError(f"seed file outside the fixtures folder: {relative}")
    return path.read_bytes()


def _seed_raw(entry: dict[str, Any], now: datetime) -> tuple[RawItem, Evidence]:
    """A seed entry as a raw item and its saved evidence (from its preset or inline)."""
    if "received_at" in entry:
        received = datetime.fromisoformat(entry["received_at"])
    else:
        received = now - timedelta(minutes=int(entry.get("minutes_ago", 0)))
    fields: dict[str, Any] = {}
    if "preset" in entry:
        preset = evidence.load_preset(entry["preset"])
        fields = {"origin": preset.origin, "title": preset.title, "body": preset.body, "url": preset.url}
        saved = preset.evidence
    else:
        saved = evidence.saved_evidence(entry.get("evidence", {}))
    for key in ("origin", "title", "body", "url", "claimed_source"):
        if key in entry:
            fields[key] = entry[key]
    if "file" in entry:
        fields["pdf"] = _fixture_bytes(entry["file"])
        fields["file_name"] = Path(entry["file"]).name
    return RawItem(received_at=received, **fields), saved


def seed_entries(path: Path = SEED_FILE) -> list[dict[str, Any]]:
    """The seed file's entries."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return list(data["items"])


def ensure_seeded(entries: Sequence[dict[str, Any]] | None = None) -> int:
    """If the feed is empty, ingest the seeded samples (through the real scanner and ladder). Returns how many."""
    with _seed_lock:
        with session() as conn:
            if not repo.is_empty(conn):
                return 0
        now = datetime.now(IST).replace(microsecond=0)
        rows = seed_entries() if entries is None else entries
        for entry in rows:
            raw, saved = _seed_raw(entry, now)
            _store(raw, _saved(saved))
        return len(rows)
