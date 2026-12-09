"""GET /api/research/{ticker} over HTTP on a seeded temp DB: contract shape, quote offsets, versions, 404s."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.domain.models import Research
from app.store import research_repo
from tests.fixtures.readapi import current_forecast, revise, seed, store


def test_unknown_ticker_and_fresh_db(client: TestClient) -> None:
    res = client.get("/api/research/XYZ")
    assert res.status_code == 404
    assert res.json()["code"] == "unknown_ticker"
    res = client.get("/api/research/HDFCBANK")
    assert res.status_code == 404
    assert res.json()["code"] == "no_run_yet"
    assert client.get("/api/research/" + "A" * 30).status_code == 422


def test_hdfcbank_matches_the_contract(client: TestClient) -> None:
    seed()
    res = client.get("/api/research/HDFCBANK")
    assert res.status_code == 200
    doc = Research.model_validate(res.json())
    assert doc.ticker == "HDFCBANK"
    assert doc.forecast is not None
    assert doc.forecast.ticker == "HDFCBANK"
    for r in doc.receipts:
        assert r.passage.quote
        assert r.passage.quote == r.passage.text[r.passage.quote_start : r.passage.quote_end]
        assert set(r.plain) == {"en", "hi"}
        assert r.chip
    assert doc.support == research_repo.support_summary(doc)
    labels = {r.label for r in doc.receipts}
    for c in research_repo.all_claims(doc):
        assert set(c.receipts) <= labels
        if c.support in ("opinion", "cut"):
            assert c.receipts == []
    assert doc.verdict is not None
    assert set(doc.verdict.receipts) <= labels


def test_version_param(client: TestClient) -> None:
    seed()
    v1 = client.get("/api/research/HDFCBANK").json()
    revise("HDFCBANK")
    store(Research.model_validate(v1).model_copy(update={"forecast": current_forecast("HDFCBANK")}))
    latest = client.get("/api/research/HDFCBANK").json()
    assert latest["forecast"]["version"] == 2
    old = client.get("/api/research/HDFCBANK?version=1").json()
    assert old["forecast"]["version"] == 1
    assert old["status"] == "stale"
    res = client.get("/api/research/HDFCBANK?version=3")
    assert res.status_code == 404
    assert res.json()["code"] == "unknown_version"
    assert client.get("/api/research/HDFCBANK?version=0").status_code == 422
