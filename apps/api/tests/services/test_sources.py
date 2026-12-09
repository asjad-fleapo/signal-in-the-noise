"""services.sources: id checks, cited pages ± 1, blocks, labels across tickers, used_in, support."""

from __future__ import annotations

import pytest

from app.citations.store import add_source, get_passages, get_source
from app.core.errors import ApiError
from app.services import sources as svc
from tests.fixtures.readapi import DEMO_SOURCE, add_doc_source, claim, doc, receipt, seed, store

PAGES = [f"Page {n} heading\n\nThe bank reported item number {n} for the quarter, in plain words." for n in range(1, 8)]


def _paged_source() -> str:
    return add_source(
        kind="filing",
        issuer="itc",
        slug="results",
        title="ITC results",
        publisher="ITC",
        url="https://www.bseindia.com/x.pdf",
        published_at="2026-10-20",
        pages=PAGES,
        paged=True,
        trust="verified",
        trust_reason="test",
    ).id


@pytest.mark.parametrize("bad", ["", "src_", "SRC_X", "src_a/../b", "src_a.b", "x_src_a", "src_" + "a" * 200])
def test_malformed_ids_are_unknown(bad: str) -> None:
    with pytest.raises(ApiError) as exc:
        svc.get_source_view(bad)
    assert (exc.value.status, exc.value.code) == (404, "unknown_source")


def test_unknown_id() -> None:
    with pytest.raises(ApiError) as exc:
        svc.get_source_view("src_nothing_here")
    assert exc.value.code == "unknown_source"


def test_uncited_source_has_no_pages() -> None:
    src = add_doc_source("Nobody cites this short note about bank deposits growing 3%.")
    view = svc.get_source_view(src.id)
    assert view.pages == []
    assert view.used_in == []
    assert view.support.total == 0


def test_only_cited_pages_and_one_either_side() -> None:
    sid = _paged_source()
    src = get_source(sid)
    assert src is not None
    page5 = next(i for i, p in enumerate(get_passages(sid)) if p["page"] == 5 and "number" in p["text"])
    store(doc("ITC", receipts=[receipt(src, "S1", "item number 5", chunk=page5)], claims=[claim("c_01")]))
    view = svc.get_source_view(sid)
    assert [p.page for p in view.pages] == [4, 5, 6]
    blocks = [b for p in view.pages for b in p.blocks]
    cited = [b for b in blocks if b.cited]
    assert len(cited) == 1
    assert cited[0].labels == ["S1"]
    assert cited[0].text[cited[0].quote_start : cited[0].quote_end] == "item number 5"
    assert {b.kind for b in blocks} == {"heading", "para"}


def test_labels_and_used_in_across_tickers() -> None:
    src = add_doc_source("Deposits at private banks grew 12% in November, faster than loans.")
    store(
        doc(
            "HDFCBANK",
            receipts=[receipt(src, "S4", "grew 12%")],
            findings=[claim("c_01", agent="research", receipts=("S4",))],
            claims=[claim("c_02", "reworded", ("S4",)), claim("c_03", "cut", ()), claim("c_04", "opinion", ())],
        ),
        doc("ICICIBANK", receipts=[receipt(src, "S2", "faster than loans")], claims=[claim("c_07", receipts=("S2",))]),
    )
    view = svc.get_source_view(src.id)
    [block] = [b for p in view.pages for b in p.blocks if b.cited]
    assert block.labels == ["S4", "S2"]  # universe order: HDFCBANK first
    assert block.text[block.quote_start : block.quote_end] == "grew 12%"
    assert [(u.ticker, u.claim_id, u.label, u.agent, u.support) for u in view.used_in] == [
        ("HDFCBANK", "c_01", "S4", "research", "supported"),
        ("HDFCBANK", "c_02", "S4", "bull", "reworded"),
        ("ICICIBANK", "c_07", "S2", "bull", "supported"),
    ]
    assert view.support.model_dump() == {"total": 3, "supported": 2, "reworded": 1, "opinion": 0, "cut": 0}


def test_cited_block_without_a_findable_quote_has_labels_but_no_offsets() -> None:
    src = add_doc_source("Deposits at private banks grew 12% in November, faster than loans.")
    bad = receipt(src, "S1", "grew 12%")
    bad = bad.model_copy(update={"passage": bad.passage.model_copy(update={"quote": "absent"})})
    store(doc("ITC", receipts=[bad], claims=[claim("c_01")]))
    [block] = [b for p in svc.get_source_view(src.id).pages for b in p.blocks]
    assert block.cited
    assert block.labels == ["S1"]
    assert block.quote_start is None
    dumped = block.model_dump()
    assert "quote_start" not in dumped
    assert dumped["labels"] == ["S1"]


def test_uncited_blocks_omit_optional_fields() -> None:
    seed()
    view = svc.get_source_view(DEMO_SOURCE)
    plain = next(b for p in view.pages for b in p.blocks if not b.cited)
    assert set(plain.model_dump()) == {"passage_id", "kind", "text", "cited"}


def test_block_kind_rule() -> None:
    assert svc.block_kind("Notes") == "heading"
    assert svc.block_kind("Net profit rose 5%.") == "para"
    assert svc.block_kind("x" * 61) == "para"


def test_other_sources_are_ignored_and_a_shared_label_is_listed_once() -> None:
    src = add_doc_source("Deposits at private banks grew 12% in November, faster than loans.")
    other = add_doc_source("Car sales rose 4% in November across the industry, dealers said.", slug="cars")
    store(
        doc("HDFCBANK", receipts=[receipt(src), receipt(other, "S2")], claims=[claim("c_01", receipts=("S1", "S2"))]),
        doc("ITC", receipts=[receipt(src)], claims=[claim("c_05")]),
    )
    view = svc.get_source_view(src.id)
    [block] = [b for p in view.pages for b in p.blocks if b.cited]
    assert block.labels == ["S1"]
    assert [(u.ticker, u.label) for u in view.used_in] == [("HDFCBANK", "S1"), ("ITC", "S1")]
