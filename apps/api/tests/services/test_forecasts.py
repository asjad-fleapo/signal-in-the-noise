"""services.forecasts: run loading, ranking, latest version with prev, and the no-run cases."""

from __future__ import annotations

import json

import pytest

from app.core.errors import ApiError
from app.services import forecasts as svc
from app.store.db import session
from tests.fixtures.readapi import revise, seed


def test_no_run_yet() -> None:
    with pytest.raises(ApiError) as exc:
        svc.list_forecasts()
    assert (exc.value.status, exc.value.code) == (404, "no_run_yet")


def test_unknown_run_id() -> None:
    seed()
    with pytest.raises(ApiError) as exc:
        svc.list_forecasts(42)
    assert exc.value.code == "no_run_yet"
    assert "42" in exc.value.detail


def test_forty_rows_ranked_with_the_fixture_run() -> None:
    report = seed()
    out = svc.list_forecasts()
    assert out.run.id == report.run_id
    assert out.run.model.model == "fixture"
    assert out.run.resolves_on == "2027-01-06"
    assert out.run.status == "done"
    assert len(out.forecasts) == 40
    assert len({f.ticker for f in out.forecasts}) == 40
    p = [f.p_yes for f in out.forecasts]
    assert p == sorted(p, reverse=True)
    assert [f.p_yes for f in svc.list_forecasts(sort="p_asc").forecasts] == sorted(p)
    assert all(f.prev is None and f.version == 1 for f in out.forecasts)
    assert svc.list_forecasts(1) == out


def test_revised_stock_shows_latest_version_and_prev() -> None:
    seed()
    revise("ITC", p_raw=90)
    itc = next(f for f in svc.list_forecasts().forecasts if f.ticker == "ITC")
    assert itc.version == 2
    assert itc.reason == "RBI shock 15:42"
    assert itc.prev is not None
    assert itc.prev.version == 1


def test_ties_keep_universe_order() -> None:
    seed()
    rows = svc.list_forecasts().forecasts
    for a, b in zip(rows, rows[1:], strict=False):
        if a.p_yes == b.p_yes:
            assert svc._ORDER[a.ticker] < svc._ORDER[b.ticker]


def test_load_run_reads_json_columns_and_falls_back() -> None:
    seed()
    with session() as conn:
        conn.execute(
            "INSERT INTO runs (kind, status, started_at, stocks_done, stocks_total, shock_json, cost_json)"
            " VALUES ('shock', 'done', '2026-12-10T15:42:00+05:30', 1, 1, ?, ?)",
            (
                json.dumps({"id": "shk_0001", "title": "RBI hike", "outcome": "changed", "stocks_rethought": 3}),
                json.dumps({"llm_calls": 4, "inr": 2.5}),
            ),
        )
        run = svc.load_run(conn, 2)
        assert svc.load_run(conn, 99) is None
    assert run is not None
    assert run.shock is not None
    assert run.shock.id == "shk_0001"
    assert run.cost.llm_calls == 4
    assert run.model.provider == "unknown"
    assert run.resolves_on == ""
    assert run.data_sources == []
