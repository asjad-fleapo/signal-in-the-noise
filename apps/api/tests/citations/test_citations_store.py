"""app/citations/store.py: normalising, dedupe, stable ids and the verified-only view for agents (citations.md §1)."""

from __future__ import annotations

from typing import Any

import pytest

from app.citations import store
from app.citations.store import add_source, get_passages, get_source, normalise, registrable_domain, used_in
from app.domain.models import Source
from app.store.db import session

PAGES = [
    "HDFC Bank Q2 FY27 results.\n\nNet interest margin was 3.46% in Q2 FY27, up from 3.40% a year ago.",
    "Deposits grew 15.2% to 27.1 lakh crore over the year.",
]


def add(**overrides: Any) -> Source:
    args: dict[str, Any] = {
        "kind": "filing",
        "issuer": "HDFCBANK",
        "slug": "Q2 FY27",
        "title": "HDFC Bank Q2 FY27 results",
        "publisher": "HDFC Bank",
        "url": "https://nsearchives.nseindia.com/corporate/HDFCBANK_q2.pdf",
        "published_at": "2026-10-17",
        "pages": PAGES,
        "trust": "verified",
        "trust_reason": "Bundled snapshot of an official document",
        "paged": True,
        "fetched_at": "2026-12-09T10:00:00+00:00",
    }
    return add_source(**{**args, **overrides})


def test_normalise() -> None:
    raw = "Café  margin​ was\t3.46%\r\nnext line\n\n\n\nnew para﻿"
    assert normalise(raw) == "Café margin was 3.46%\nnext line\n\nnew para"


@pytest.mark.parametrize(
    ("url", "domain"),
    [
        ("https://nsearchives.nseindia.com/corporate/x.pdf", "nseindia.com"),
        ("https://www.sbi.co.in/a", "sbi.co.in"),
        ("https://www.icici.bank.in/a", "icici.bank.in"),
        ("https://rbi.org.in/", "rbi.org.in"),
        ("https://localhost/", "localhost"),
        (None, "user"),
        ("", "user"),
    ],
)
def test_registrable_domain(url: str | None, domain: str) -> None:
    assert registrable_domain(url) == domain


def test_source_id_format() -> None:
    assert store.base_source_id("HDFCBANK", "Q2 FY27") == "src_hdfcbank_q2_fy27"
    assert store.base_source_id("rbi", "policy 2026-12-05") == "src_rbi_policy_2026_12_05"
    assert store.slugify("!!!") == "doc"
    assert len(store.slugify("x" * 200)) == store.MAX_SLUG_CHARS


def test_add_source_stores_source_and_passages() -> None:
    src = add()
    assert src.id == "src_hdfcbank_q2_fy27"
    assert src.domain == "nseindia.com"
    assert src.pages == 2
    assert src.trust == "verified"
    assert len(src.sha256) == 64
    assert get_source(src.id) == src
    passages = get_passages(src.id)
    assert [p["id"] for p in passages] == [f"{src.id}:p1:c1", f"{src.id}:p1:c2", f"{src.id}:p2:c1"]
    assert passages[1]["text"] == "Net interest margin was 3.46% in Q2 FY27, up from 3.40% a year ago."
    assert passages[2]["page"] == 2


def test_same_document_twice_returns_the_same_source() -> None:
    first = add()
    second = add(pages=[p.replace(" was ", " was​ ") for p in PAGES], title="Another title")
    assert second == first
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1


def test_different_text_under_the_same_slug_gets_a_hash_suffix() -> None:
    first = add()
    second = add(pages=["A different document with 1 number in it."])
    third = add(pages=["A third document with 2 numbers: 3."])
    assert second.id == f"{first.id}_{second.sha256[:4]}"
    assert third.id.startswith(f"{first.id}_")
    assert len({first.id, second.id, third.id}) == 3
    assert get_source(first.id) == first  # ids never change once written


def test_unpaged_source_and_pasted_text() -> None:
    src = add(kind="user", issuer="user", slug="note", url=None, paged=False, pages=["A pasted note about 3 things."])
    assert src.domain == "user"
    assert src.pages is None
    assert src.url is None
    assert [p["page"] for p in get_passages(src.id)] == [0]


@pytest.mark.parametrize("trust", ["unverified", "rejected", "injection"])
def test_agents_never_see_passages_of_unverified_sources(trust: str) -> None:
    src = add(trust=trust)
    assert get_passages(src.id, for_agents=True) == []
    assert len(get_passages(src.id)) == 3  # still stored for the News check screen


def test_agents_see_verified_passages() -> None:
    assert len(get_passages(add().id, for_agents=True)) == 3


def test_unknown_source() -> None:
    assert get_source("src_nope") is None
    assert get_passages("src_nope") == []


def test_fetched_at_defaults_to_now() -> None:
    assert add(fetched_at=None).fetched_at.endswith("+00:00")


def test_used_in_is_zero_until_claims_exist() -> None:
    assert used_in(f"{add().id}:p1:c1") == 0
