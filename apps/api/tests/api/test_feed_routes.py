"""GET /api/feed: contract shape, seeded samples, comma filters, validation errors."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_empty_db_shows_the_six_seeded_samples(client: TestClient) -> None:
    res = client.get("/api/feed")
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"items", "counts", "caught_today"}
    assert len(body["items"]) == 6
    assert body["counts"] == {"verified": 2, "unverified": 1, "rejected": 2, "injection": 1}
    assert isinstance(body["caught_today"], int)
    first = body["items"][0]
    assert first["id"].startswith("fd_")
    assert first["reasons"]
    assert first["trust_reason"]


def test_trust_filter_takes_a_comma_list(client: TestClient) -> None:
    body = client.get("/api/feed", params={"trust": "rejected,injection"}).json()
    assert sorted(i["trust"] for i in body["items"]) == ["injection", "rejected", "rejected"]


def test_rejected_items_carry_reasons_and_the_burst(client: TestClient) -> None:
    items = client.get("/api/feed?trust=rejected").json()["items"]
    fraud = next(i for i in items if i["burst"])
    assert sum(fraud["burst"]["per_minute"]) == fraud["burst"]["accounts"]
    assert all(r["ok"] is False for r in fraud["reasons"])
    assert fraud["used_in_research"] is False


def test_injection_item_shows_the_exhibit_but_no_body(client: TestClient) -> None:
    (trick,) = client.get("/api/feed?trust=injection").json()["items"]
    assert trick["injection"]["technique"] == "white text on white"
    assert trick["body_preview"] == ""


def test_ticker_filter_and_limit(client: TestClient) -> None:
    assert len(client.get("/api/feed?ticker=hdfcbank").json()["items"]) == 2
    assert len(client.get("/api/feed?limit=1").json()["items"]) == 1


def test_bad_filters_get_contract_errors(client: TestClient) -> None:
    bad = client.get("/api/feed?trust=maybe")
    assert bad.status_code == 422
    assert bad.json()["code"] == "bad_filter"
    unknown = client.get("/api/feed?ticker=ACME")
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "unknown_ticker"


def test_limits_and_lengths_are_validated(client: TestClient) -> None:
    assert client.get("/api/feed?limit=0").status_code == 422
    assert client.get("/api/feed?limit=201").status_code == 422
    assert client.get("/api/feed", params={"trust": "x" * 101}).status_code == 422
