"""GET /api/ledger and /api/ledger/summary: contract shape, filters, paging, errors; no write routes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.fixtures.report_card.seed import seed_run


def test_empty_ledger(client: TestClient) -> None:
    res = client.get("/api/ledger")
    assert res.status_code == 200
    assert res.json() == {"rows": [], "total": 0}


def test_summary_before_any_run(client: TestClient) -> None:
    res = client.get("/api/ledger/summary")
    assert res.status_code == 404
    assert res.json()["code"] == "no_run_yet"


def test_ledger_rows_in_the_contract_shape(client: TestClient) -> None:
    seed_run()
    body = client.get("/api/ledger", params={"run": "latest", "limit": 8, "offset": 0}).json()
    assert body["total"] == 40
    assert len(body["rows"]) == 8
    first = body["rows"][0]
    assert set(first) == {"id", "ticker", "name", "question", "status", "source_count", "resolves_on", "versions"}
    assert first["id"] == "F-0281"
    assert first["status"] == "open"
    v1, v2 = first["versions"]
    assert v1 == {
        "version": 1, "p_yes": 62, "band": [55, 68], "committed_at": "2026-12-09T15:30:00+05:30", "reason": None,
        "superseded": True, "source_count": 6,
    }  # fmt: skip
    assert (v2["p_yes"], v2["band"], v2["reason"], v2["superseded"]) == (54, [47, 60], "RBI shock 15:42", False)


def test_filters_and_run_id(client: TestClient) -> None:
    seed_run()
    assert client.get("/api/ledger", params={"ticker": "infy"}).json()["total"] == 1
    assert client.get("/api/ledger", params={"status": "open"}).json()["total"] == 40
    assert client.get("/api/ledger", params={"run": "7", "offset": 39}).json()["rows"][0]["id"] == "F-0320"
    assert client.get("/api/ledger/summary", params={"run": "7"}).json()["revised"] == 4


def test_summary(client: TestClient) -> None:
    seed_run()
    body = client.get("/api/ledger/summary").json()
    assert set(body) == {"run_id", "open", "resolved", "avg_p_yes", "next_resolution", "brier_live", "revised"}
    assert (body["run_id"], body["open"], body["resolved"], body["revised"]) == (7, 40, 0, 4)
    assert body["next_resolution"] == "2027-01-06"
    assert body["brier_live"] is None


def test_bad_input_is_rejected(client: TestClient) -> None:
    for params in (
        {"run": "previous"},
        {"run": "-1"},
        {"status": "maybe"},
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
        {"ticker": "x' OR 1=1 --"},
    ):
        assert client.get("/api/ledger", params=params).status_code == 422, params


def test_there_is_no_route_that_changes_a_forecast(client: TestClient) -> None:
    seed_run()
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert client.request(method, "/api/ledger").status_code == 405
    assert client.get("/api/ledger").json()["total"] == 40
