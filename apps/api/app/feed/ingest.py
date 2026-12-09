"""Feed ingestion, in the order of trust-and-injection.md §1. Every item is untrusted until the ladder says otherwise.

1. Hash the raw content; the same content twice returns the item stored the first time.
2. Run the injection scanner on everything the item carries (title, body, claimed source, PDF or HTML).
   A hit stops here: `trust = "injection"`, no ladder, no source row, nothing from the document is used.
3. Find the stocks it names by alias match (no LLM).
4. Gather evidence and run the trust ladder.
5. Only `verified` items are stored with `citations.store.add_source` so agents can cite them.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.citations import store as citations
from app.citations.store import SourceKind, registrable_domain
from app.data import universe
from app.domain.models import FeedItem, FeedReason, FileInfo, Trust
from app.feed import repo
from app.feed.evidence import Gatherer
from app.guardrails import injection_scanner as scanner
from app.guardrails.trust_ladder import INJECTION_REASON, Claim, Origin, TrustResult, assess

MAX_TITLE_CHARS = 300
MAX_BODY_CHARS = 4_000  # the POST /api/shock text limit (api-contract §13)
MAX_CLAIMED_SOURCE_CHARS = 200
PREVIEW_CHARS = 200
UNREADABLE_REASON = "We could not check this file completely, so it is held and not used."
PUT_ASIDE = "Put aside: no AI agent read it"

SOURCE_KIND: dict[Origin, SourceKind] = {
    "rbi": "rbi",
    "exchange": "filing",
    "rss": "news",
    "social": "user",
    "user": "user",
}
PUBLISHER: dict[Origin, str] = {
    "rbi": "Reserve Bank of India",
    "exchange": "Exchange filing",
    "rss": "News feed",
    "social": "Social post",
    "user": "Pasted text",
}


class ItemTooLargeError(ValueError):
    """A field is over its limit. `field` names it; the message states the limit in plain words."""

    def __init__(self, field: str, limit: str) -> None:
        super().__init__(f"The {field} is too long (limit {limit}).")
        self.field = field


@dataclass(frozen=True)
class RawItem:
    """An item as it arrives. Text fields are untrusted; `pdf` and `html` are raw bytes or markup."""

    origin: Origin
    title: str
    received_at: datetime
    body: str = ""
    url: str | None = None
    claimed_source: str | None = None
    file_name: str | None = None
    pdf: bytes | None = None
    html: str | None = None
    breaking: bool = False
    shock_id: str | None = None

    def validate(self) -> None:
        """Refuse oversized fields before any work is done."""
        if len(self.title) > MAX_TITLE_CHARS:
            raise ItemTooLargeError("title", f"{MAX_TITLE_CHARS} characters")
        if len(self.body) > MAX_BODY_CHARS:
            raise ItemTooLargeError("text", f"{MAX_BODY_CHARS:,} characters")
        if self.claimed_source and len(self.claimed_source) > MAX_CLAIMED_SOURCE_CHARS:
            raise ItemTooLargeError("source name", f"{MAX_CLAIMED_SOURCE_CHARS} characters")
        if self.pdf is not None and len(self.pdf) > scanner.MAX_PDF_BYTES:
            raise ItemTooLargeError("file", "5 MB")
        if self.html is not None and len(self.html) > scanner.MAX_HTML_CHARS:
            raise ItemTooLargeError("page", "2 MB")

    def sha256(self) -> str:
        """Hash of the raw content (file bytes or markup when present, else the text fields and link)."""
        digest = hashlib.sha256()
        for part in (self.origin, self.title, self.body, self.url or "", self.html or ""):
            digest.update(part.encode("utf-8") + b"\x00")
        digest.update(self.pdf or b"")
        return digest.hexdigest()


def scan(raw: RawItem) -> scanner.ScanResult:
    """Scan everything the item carries; findings from all parts are merged.

    `clean_text` is the document's (PDF or HTML) when there is one, else the title and body. The claimed
    source is scanned too but never becomes part of the text the ladder reads.
    """
    text_scan = scanner.scan_text(f"{raw.title}\n\n{raw.body}".strip())
    parts = [text_scan]
    if raw.claimed_source:
        parts.append(scanner.scan_text(raw.claimed_source))
    doc: scanner.ScanResult | None = None
    if raw.pdf is not None:
        doc = scanner.scan_pdf(raw.pdf)
    elif raw.html is not None:
        doc = scanner.scan_html(raw.html)
    if doc is not None:
        parts.insert(0, doc)
    return scanner.ScanResult(
        findings=tuple(f for part in parts for f in part.findings),
        error=next((part.error for part in parts if part.error), None),
        pages=doc.pages if doc else None,
        ms=sum(part.ms for part in parts),
        clean_text=f"{raw.title}\n\n{doc.clean_text}".strip() if doc else text_scan.clean_text,
    )


_FINDING_LINE: dict[str, str] = {
    "instruction_pattern": "It tries to give our AI an order",
    "hidden_chars": "Hidden characters in the text",
    "encoded_blob": "An encoded instruction",
    "active_content": "Active content in the file",
}


def injection_reasons(result: scanner.ScanResult) -> list[FeedReason]:
    """Plain lines for a scanner hit, one per kind of finding. The hidden text itself is never copied in."""
    lines: list[str] = []
    for finding in result.findings:
        if not finding.blocking:
            continue
        if finding.check_key == "hidden_text":
            where = f" on page {finding.page}" if finding.page else ""
            line = f"Hidden text{where} ({finding.technique})"
        else:
            line = _FINDING_LINE.get(finding.check_key, finding.technique.capitalize())
        if line not in lines:
            lines.append(line)
    return [*(FeedReason(ok=False, text=line) for line in lines), FeedReason(ok=True, text=PUT_ASIDE)]


def _name_words(file_name: str | None) -> str:
    """A file name as words, so "TCS_analyst_note.pdf" can match the alias "TCS"."""
    return re.sub(r"[_.\-]+", " ", file_name or "")


def _preview(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= PREVIEW_CHARS else text[: PREVIEW_CHARS - 1].rstrip() + "…"


def _base_item(raw: RawItem, *, trust: Trust, trust_reason: str, reasons: list[FeedReason]) -> FeedItem:
    return FeedItem(
        id="",
        received_at=raw.received_at.astimezone(universe.IST).isoformat(),  # one zone, so rows sort as text
        origin=raw.origin,
        title=raw.title,
        body_preview="",
        claimed_source=raw.claimed_source,
        url=raw.url,
        file_name=raw.file_name,
        trust=trust,
        trust_reason=trust_reason,
        reasons=reasons,
        shock_id=raw.shock_id,
    )


def _add_source(raw: RawItem, text: str, tickers: Sequence[str], verdict: TrustResult) -> None:
    citations.add_source(
        kind=SOURCE_KIND[raw.origin],
        issuer=tickers[0].lower() if tickers else raw.origin,
        slug=raw.title,
        title=raw.title,
        publisher=registrable_domain(raw.url) if raw.url else PUBLISHER[raw.origin],
        url=raw.url,
        published_at=raw.received_at.isoformat(),
        pages=[text],
        trust="verified",
        trust_reason=verdict.trust_reason,
    )


def ingest(
    raw: RawItem,
    *,
    conn: sqlite3.Connection,
    gather: Gatherer,
    mirror_hosts: Sequence[str] = (),
) -> tuple[FeedItem, TrustResult | None]:
    """Run one item through §1 and store it. Returns the stored item and the ladder verdict (None if no ladder ran).

    `conn` must not hold an open write transaction: a verified item is added to the source store
    (its own connection) before the feed row is written on `conn`.
    """
    raw.validate()
    sha = raw.sha256()
    existing = repo.find_by_sha(conn, sha)
    if existing is not None:
        return existing, None

    result = scan(raw)
    file_info = FileInfo(pages=result.pages or 0, bytes=len(raw.pdf)) if raw.pdf is not None else None
    if result.hit:
        # Quarantined: nothing from the document goes anywhere near an agent. Tickers (for the "unchanged"
        # list) come from a plain alias match in code on the file name, title and visible text.
        item = _base_item(raw, trust="injection", trust_reason=INJECTION_REASON, reasons=injection_reasons(result))
        item = item.model_copy(
            update={
                "tickers": universe.by_alias(f"{_name_words(raw.file_name)}\n{result.clean_text}"),
                "injection": result.injection(),
                "file": file_info,
            }
        )
        return repo.insert(conn, item, sha), None

    text = result.clean_text
    tickers = universe.by_alias(f"{_name_words(raw.file_name)}\n{text}")
    has_doc = raw.pdf is not None or raw.html is not None
    preview = _preview(text.removeprefix(raw.title) if has_doc else raw.body)
    if result.error:
        reasons = [FeedReason(ok=None, text=result.message or UNREADABLE_REASON)]
        item = _base_item(raw, trust="unverified", trust_reason=UNREADABLE_REASON, reasons=reasons)
        item = item.model_copy(update={"tickers": tickers, "body_preview": preview, "file": file_info})
        return repo.insert(conn, item, sha), None

    claim = Claim(
        text=text,
        url=raw.url,
        tickers=tuple(tickers),
        origin=raw.origin,
        received_at=raw.received_at,
        breaking=raw.breaking,
    )
    verdict = assess(claim, gather(claim), mirror_hosts=mirror_hosts)
    verified = verdict.trust == "verified"
    if verified:
        _add_source(raw, text, tickers, verdict)
    item = _base_item(raw, trust=verdict.trust, trust_reason=verdict.trust_reason, reasons=verdict.reasons)
    item = item.model_copy(
        update={
            "tickers": tickers,
            "body_preview": preview,
            "used_in_research": verified,
            "burst": verdict.burst,
            "file": file_info,
        }
    )
    return repo.insert(conn, item, sha), verdict
