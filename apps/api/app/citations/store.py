"""The source store: every document the desk reads, stored once with stable passage ids.

design/dost/logic/citations.md §1:
1. Normalise text: Unicode NFC, runs of spaces collapsed, paragraph breaks kept, zero-width characters
   stripped. The injection scanner must already have seen the raw text: stripping zero-width
   characters first would hide what it looks for, so callers scan before calling `add_source`.
2. sha256 of the normalised text dedupes: the same document added twice returns the first source.
3. Source id `src_{issuer}_{slug}`, lower case. If that id is taken by different text, the first
   4 hex of the hash are appended. Ids never change once written.
4. `domain` is the registrable domain of the URL (`nseindia.com`), or `user` for pasted text.
5. Only `verified` sources can be cited: `get_passages(..., for_agents=True)` returns nothing for others.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import unicodedata
from datetime import UTC, datetime
from typing import Literal, TypedDict
from urllib.parse import urlsplit

from app.citations.chunker import chunk
from app.domain.models import Source, Trust
from app.store.db import session
from app.store.research_repo import current_research, published_claims

SourceKind = Literal["filing", "rbi", "news", "prices", "transcript", "user"]
ZERO_WIDTH = re.compile("[​‌‍⁠﻿­]")
PAGE_BREAK = "\f"  # separates pages in `sources.text`
# Two-label public suffixes we meet (Indian sites mostly): the registrable domain keeps one more label.
SECOND_LEVEL_SUFFIXES = frozenset(
    {
        "bank.in",
        "co.in",
        "org.in",
        "gov.in",
        "net.in",
        "ac.in",
        "nic.in",
        "res.in",
        "co.uk",
        "org.uk",
        "com.au",
        "co.jp",
    }
)
MAX_SLUG_CHARS = 60


class StoredPassage(TypedDict):
    """A passage as stored: the contract `Passage` minus the quote fields, which belong to a claim."""

    id: str
    source_id: str
    page: int | None
    text: str


def normalise(text: str) -> str:
    """NFC, zero-width characters removed, spaces and tabs collapsed, line breaks kept, 3+ newlines cut to 2."""
    text = ZERO_WIDTH.sub("", unicodedata.normalize("NFC", text))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def registrable_domain(url: str | None) -> str:
    """Registrable domain: `nsearchives.nseindia.com` gives `nseindia.com`, `www.sbi.co.in` gives `sbi.co.in`.

    No URL (pasted text) gives `user`.
    """
    if not url:
        return "user"
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    labels = host.split(".")
    if len(labels) <= 2:
        return host or "user"
    keep = 3 if ".".join(labels[-2:]) in SECOND_LEVEL_SUFFIXES else 2
    return ".".join(labels[-keep:])


def slugify(text: str) -> str:
    """Lower case, runs of anything but a-z and 0-9 become one underscore, trimmed."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:MAX_SLUG_CHARS].rstrip("_") or "doc"


def base_source_id(issuer: str, slug: str) -> str:
    """`src_{issuer}_{slug}` in lower case, for example `src_hdfcbank_q2fy27`."""
    return f"src_{slugify(issuer)}_{slugify(slug)}"


def _row_to_source(row: sqlite3.Row) -> Source:
    return Source(
        id=row["id"],
        kind=row["kind"],
        title=row["title"],
        publisher=row["publisher"] or "",
        domain=row["domain"] or "",
        url=row["url"],
        published_at=row["published_at"] or "",
        fetched_at=row["fetched_at"] or "",
        pages=row["pages"],
        trust=row["trust"],
        trust_reason=row["trust_reason"] or "",
        sha256=row["sha256"] or "",
    )


def _free_id(conn: sqlite3.Connection, base: str, digest: str) -> str:
    """`base` if unused, else base plus 4, 6, 8 ... hex of the hash until it is free."""
    candidate = base
    width = 4
    while conn.execute("SELECT 1 FROM sources WHERE id = ?", (candidate,)).fetchone():
        candidate = f"{base}_{digest[:width]}"
        width += 2
    return candidate


def add_source(
    *,
    kind: SourceKind,
    issuer: str,
    slug: str,
    title: str,
    publisher: str,
    url: str | None,
    published_at: str,
    pages: list[str],
    trust: Trust,
    trust_reason: str,
    paged: bool = False,
    fetched_at: str | None = None,
) -> Source:
    """Store a document and its passages, or return the existing source with the same normalised text.

    `pages` is text per page (`paged=True` for PDFs, so passage pages count from 1) or a single page.
    The caller must have run the injection scanner on the raw text first (see the module docstring).
    """
    clean_pages = [normalise(p) for p in pages]
    full_text = PAGE_BREAK.join(clean_pages)
    digest = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    with session() as conn:
        existing = conn.execute("SELECT * FROM sources WHERE sha256 = ?", (digest,)).fetchone()
        if existing:
            return _row_to_source(existing)
        source_id = _free_id(conn, base_source_id(issuer, slug), digest)
        conn.execute(
            "INSERT INTO sources (id, kind, title, publisher, domain, url, published_at, fetched_at, pages, trust,"
            " trust_reason, sha256, text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                source_id,
                kind,
                normalise(title),
                normalise(publisher),
                registrable_domain(url),
                url,
                published_at,
                fetched_at or datetime.now(UTC).replace(microsecond=0).isoformat(),
                len(clean_pages) if paged else None,
                trust,
                trust_reason,
                digest,
                full_text,
            ),
        )
        conn.executemany(
            "INSERT INTO passages (id, source_id, page, text) VALUES (?, ?, ?, ?)",
            [(c.id, source_id, c.page, c.text) for c in chunk(clean_pages, source_id, paged=paged)],
        )
        row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return _row_to_source(row)


def get_source(source_id: str) -> Source | None:
    """The stored source, or None."""
    with session() as conn:
        row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return _row_to_source(row) if row else None


def get_passages(source_id: str, *, for_agents: bool = False) -> list[StoredPassage]:
    """Passages of a source in reading order. With `for_agents=True`, nothing unless the source is verified."""
    with session() as conn:
        rows = conn.execute(
            "SELECT p.id, p.source_id, p.page, p.text FROM passages p JOIN sources s ON s.id = p.source_id"
            " WHERE p.source_id = ? AND (? = 0 OR s.trust = 'verified') ORDER BY p.rowid",
            (source_id, int(for_agents)),
        ).fetchall()
    return [{"id": r["id"], "source_id": r["source_id"], "page": r["page"], "text": r["text"]} for r in rows]


def used_in(passage_id: str) -> int:
    """How many published claims (supported or reworded) cite `passage_id`, across every ticker's latest research."""
    with session() as conn:
        docs = current_research(conn)
    total = 0
    for doc in docs:
        labels = {r.label for r in doc.receipts if r.passage.id == passage_id}
        if labels:
            total += sum(1 for c in published_claims(doc) if labels.intersection(c.receipts))
    return total
