"""GET /api/sources/{id} over HTTP: seeded filing, cited pages, labels, used_in without cut claims, text stays text."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.sources import SourceView
from tests.fixtures.readapi import DEMO_SOURCE, add_doc_source, claim, doc, receipt, seed, store


def test_seeded_filing(client: TestClient) -> None:
    seed()
    res = client.get(f"/api/sources/{DEMO_SOURCE}")
    assert res.status_code == 200
    view = SourceView.model_validate(res.json())
    assert view.source.id == DEMO_SOURCE
    assert view.source.trust == "verified"
    cited = [b for p in view.pages for b in p.blocks if b.cited]
    assert sorted(label for b in cited for label in b.labels or []) == ["S1", "S2", "S3", "S4", "S5", "S6"]
    for b in cited:
        assert b.quote_start is not None
        assert b.quote_end is not None
    assert {u.claim_id for u in view.used_in}.isdisjoint({"c_09", "c_11"})  # the opinion and the cut claim
    assert view.support.total == len(view.used_in)
    assert view.support.cut == 0
    assert view.support.opinion == 0


def test_unknown_and_malformed_ids(client: TestClient) -> None:
    for sid in ("src_nope", "SRC_X", "src_a.b", "notasource"):
        res = client.get(f"/api/sources/{sid}")
        assert res.status_code == 404, sid
        assert res.json()["code"] == "unknown_source"
    assert client.get("/api/sources/src_" + "a" * 200).status_code == 422


def test_document_markup_is_returned_as_plain_text(client: TestClient) -> None:
    text = 'Deposits grew 12% in November. <script>alert("x")</script> Loans grew 9%.'
    src = add_doc_source(text)
    store(doc("ITC", receipts=[receipt(src, "S1", "Deposits grew 12%")], claims=[claim("c_01")]))
    res = client.get(f"/api/sources/{src.id}")
    assert res.headers["content-type"].startswith("application/json")
    blocks = [b for p in res.json()["pages"] for b in p["blocks"]]
    assert any('<script>alert("x")</script>' in b["text"] for b in blocks)
