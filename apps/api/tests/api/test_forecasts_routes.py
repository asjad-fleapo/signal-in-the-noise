"""GET /api/forecasts over HTTP on a seeded temp DB: shape, 40 rows, sort, prev, query checks, 404."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import DISCLAIMER
from app.services.forecasts import ForecastsResponse
from tests.fixtures.readapi import revise, seed


def test_fresh_db_is_no_run_yet(client: TestClient) -> None:
    res = client.get("/api/forecasts")
    assert res.status_code == 404
    assert res.json()["code"] == "no_run_yet"


def test_forty_latest_rows_sorted_by_chance(client: TestClient) -> None:
    seed()
    revise("ITC", p_raw=95)
    res = client.get("/api/forecasts?run=latest&sort=p_desc")
    assert res.status_code == 200
    assert res.headers["X-Disclaimer"] == DISCLAIMER
    body = ForecastsResponse.model_validate(res.json())
    assert len(body.forecasts) == 40
    p = [f.p_yes for f in body.forecasts]
    assert p == sorted(p, reverse=True)
    for f in body.forecasts:
        assert (f.prev is not None) == (f.version > 1)
    itc = next(f for f in body.forecasts if f.ticker == "ITC")
    assert itc.version == 2
    assert itc.prev is not None
    assert itc.prev.version == 1
    assert body.run.model.model == "fixture"


def test_run_by_id_and_unknown_run(client: TestClient) -> None:
    seed()
    assert client.get("/api/forecasts?run=1").status_code == 200
    res = client.get("/api/forecasts?run=7")
    assert res.status_code == 404
    assert res.json()["code"] == "no_run_yet"


def test_query_values_are_checked(client: TestClient) -> None:
    for query in ("run=0", "run=abc", "run=1;DROP", "run=" + "9" * 12, "sort=random"):
        assert client.get(f"/api/forecasts?{query}").status_code == 422, query
