"""GET /api/sources/{source_id}: a stored document, the pages around what was cited, and who cited it.

- Only pages holding a cited passage, plus one page either side, are returned; the full original stays
  behind `source.url`. A page is one block per stored passage, in reading order.
- `used_in` lists every published claim (supported or reworded) citing this source in any ticker's latest
  research. Cut and opinion claims carry no receipts and never appear (`research_repo.published_claims`).
- Document text goes out as plain JSON strings. It is data: the UI renders it as text nodes only.
- The id is checked against `src_[a-z0-9_]+` before any lookup; it is never used as a path.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, SerializerFunctionWrapHandler, model_serializer

from app.citations import store as citations
from app.core.errors import ApiError
from app.data import universe
from app.domain.models import Agent, Research, Source, Support, SupportSummary
from app.store import research_repo
from app.store.db import session

SOURCE_ID = re.compile(r"src_[a-z0-9_]{1,160}")
HEADING_MAX_CHARS = 60  # spec 06: a short block with no full stop reads as a heading
CONTEXT_PAGES = 1
_ORDER = {t: i for i, t in enumerate(universe.TICKERS)}


class Block(BaseModel):
    """One passage on a page; quote offsets and receipt labels only when it is cited."""

    passage_id: str | None
    kind: Literal["heading", "para"]
    text: str
    cited: bool
    quote_start: int | None = None
    quote_end: int | None = None
    labels: list[str] | None = None

    @model_serializer(mode="wrap")
    def _omit_absent(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Leave out `quote_start`, `quote_end` and `labels` on uncited blocks (optional in the contract)."""
        data: dict[str, Any] = handler(self)
        return {k: v for k, v in data.items() if v is not None or k == "passage_id"}


class Page(BaseModel):
    page: int
    blocks: list[Block]


class UsedIn(BaseModel):
    ticker: str
    claim_id: str
    claim_text: str
    support: Support
    label: str
    agent: Agent | Literal["research"]


class SourceView(BaseModel):
    """Endpoint 8's response (`SourceView` in apps/web/src/types.ts)."""

    source: Source
    pages: list[Page]
    used_in: list[UsedIn]
    support: SupportSummary


@dataclass
class _Cite:
    quote: str
    labels: list[str] = field(default_factory=list)


def block_kind(text: str) -> Literal["heading", "para"]:
    """`heading` for a short line with no full stop, else `para`."""
    return "heading" if len(text) <= HEADING_MAX_CHARS and "." not in text else "para"


def _citations(source_id: str, docs: Iterable[Research]) -> tuple[dict[str, _Cite], list[UsedIn]]:
    """Cited passages of this source (first quote seen, every label) and the published claims citing them."""
    cites: dict[str, _Cite] = {}
    used: list[UsedIn] = []
    for doc in sorted(docs, key=lambda d: _ORDER.get(d.ticker, len(_ORDER))):
        claims = research_repo.published_claims(doc)
        for receipt in doc.receipts:
            if receipt.source.id != source_id:
                continue
            cite = cites.setdefault(receipt.passage.id, _Cite(quote=receipt.passage.quote))
            if receipt.label not in cite.labels:
                cite.labels.append(receipt.label)
            used.extend(
                UsedIn(
                    ticker=doc.ticker,
                    claim_id=c.id,
                    claim_text=c.text,
                    support=c.support,
                    label=receipt.label,
                    agent=c.agent,
                )
                for c in claims
                if receipt.label in c.receipts
            )
    return cites, used


def _block(passage: citations.StoredPassage, cite: _Cite | None) -> Block:
    text = passage["text"]
    block = Block(passage_id=passage["id"], kind=block_kind(text), text=text, cited=cite is not None)
    if cite is None:
        return block
    start = text.find(cite.quote) if cite.quote else -1
    if start >= 0:
        block.quote_start, block.quote_end = start, start + len(cite.quote)
    block.labels = cite.labels
    return block


def _pages(passages: list[citations.StoredPassage], cites: dict[str, _Cite]) -> list[Page]:
    cited_pages = {p["page"] or 0 for p in passages if p["id"] in cites}
    keep = {n for c in cited_pages for n in range(c - CONTEXT_PAGES, c + CONTEXT_PAGES + 1)}
    pages: dict[int, list[Block]] = {}
    for p in passages:
        number = p["page"] or 0
        if number in keep:
            pages.setdefault(number, []).append(_block(p, cites.get(p["id"])))
    return [Page(page=n, blocks=blocks) for n, blocks in sorted(pages.items())]


def _summary(used: list[UsedIn]) -> SupportSummary:
    supported = sum(1 for u in used if u.support == "supported")
    reworded = sum(1 for u in used if u.support == "reworded")
    return SupportSummary(total=supported + reworded, supported=supported, reworded=reworded, opinion=0, cut=0)


def get_source_view(source_id: str) -> SourceView:
    """The source viewer payload; 404 `unknown_source` for a malformed or unknown id."""
    if not SOURCE_ID.fullmatch(source_id):
        raise ApiError(404, "unknown_source", "We have no stored document with that id.")
    source = citations.get_source(source_id)
    if source is None:
        raise ApiError(404, "unknown_source", "We have no stored document with that id.")
    with session() as conn:
        docs = research_repo.current_research(conn)
    cites, used = _citations(source_id, docs)
    pages = _pages(citations.get_passages(source_id), cites)
    return SourceView(source=source, pages=pages, used_in=used, support=_summary(used))
