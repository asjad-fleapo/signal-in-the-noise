"""app/api/stress.py over HTTP: preset GET, custom POST and its 422 validation, on a seeded temp DB."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.data import universe
from app.data.universe import IST
from app.domain.models import StressResult
from app.main import DISCLAIMER
from app.services import portfolio as book_svc
from app.services import stress as svc
from app.services.stress import StressReport
from tests.portfolio.seed import BASE, P_YES, closes, seed_run, trading_days

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
URL = "/api/portfolio/stress"


@pytest.fixture(autouse=True)
def prices(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    book_svc.reset_cache()
    svc.reset_cache()
    monkeypatch.setattr(book_svc, "load_closes", lambda tickers: closes([*P_YES, *tickers], trading_days(BASE, 2)))
    monkeypatch.setattr(universe, "now_ist", lambda: NOW)
    yield
    book_svc.reset_cache()
    svc.reset_cache()


def test_get_returns_the_four_presets(client: TestClient) -> None:
    seed_run()
    res = client.get(URL)
    assert res.status_code == 200
    assert res.headers["X-Disclaimer"] == DISCLAIMER
    report = StressReport.model_validate(res.json())
    assert [r.key for r in report.results] == ["repo_50", "nifty_10", "it_15", "inr_5"]
    assert all(r.label and r.plan_text for r in report.results)
    assert report.as_of.startswith("2026-12-10")


def test_get_before_any_run_is_an_all_cash_book(client: TestClient) -> None:
    body = client.get(URL).json()
    assert [r["portfolio_pct"] for r in body["results"]] == [0.0] * 4


def test_post_custom_scenario(client: TestClient) -> None:
    seed_run()
    res = client.post(URL, json={"shocks": {"nifty_pct": -20, "sector": {"IT": -10}}})
    assert res.status_code == 200
    r = StressResult.model_validate(res.json())
    assert (r.key, r.label) == ("custom", "NIFTY −20%, IT −10%")
    assert r.shocks == {"nifty_pct": -20, "sector.IT": -10}
    assert r.portfolio_pct < 0


def test_post_keeps_a_plain_label(client: TestClient) -> None:
    res = client.post(URL, json={"label": "  Rate hike day  ", "shocks": {"repo_bps": 25}})
    assert res.json()["label"] == "Rate hike day"


@pytest.mark.parametrize(
    "body",
    [
        {"shocks": {}},  # all zero
        {"shocks": {"nifty_pct": 0, "repo_bps": 0, "sector": {"IT": 0}}},
        {"shocks": {"nifty_pct": -31}},
        {"shocks": {"nifty_pct": 30.5}},
        {"shocks": {"repo_bps": 201}},
        {"shocks": {"usdinr_pct": -21}},
        {"shocks": {"sector": {"IT": -51}}},
        {"shocks": {"sector": {"Crypto": -10}}},  # unknown sector
        {"shocks": {"nifty_pct": "NaN"}},
        {"shocks": {"nifty_pct": -5, "vix": 10}},  # unknown field
        {"shocks": {"nifty_pct": -5}, "order": "sell"},
        {"label": "<script>", "shocks": {"nifty_pct": -5}},
        {"label": "x" * 81, "shocks": {"nifty_pct": -5}},
        {"label": "a\nb", "shocks": {"nifty_pct": -5}},
        {"label": "fine"},  # shocks missing
        {"shocks": {"sector": dict.fromkeys([*universe.SECTORS, "Extra"], -1)}},  # too many entries
    ],
)
def test_post_rejects_bad_input_with_422(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post(URL, json=body).status_code == 422


def test_unknown_sector_error_names_the_choices(client: TestClient) -> None:
    detail = client.post(URL, json={"shocks": {"sector": {"Crypto": -10}}}).json()["detail"]
    assert "unknown sector 'Crypto'" in detail[0]["msg"]
    assert "Banking" in detail[0]["msg"]


def test_all_zero_error_is_plain(client: TestClient) -> None:
    detail = client.post(URL, json={"shocks": {"nifty_pct": 0}}).json()["detail"]
    assert "move at least one shock away from zero" in detail[0]["msg"]


def test_post_accepts_the_edges_of_every_range(client: TestClient) -> None:
    body = {"shocks": {"nifty_pct": -30, "repo_bps": 200, "usdinr_pct": 20, "sector": {"Pharma": 50}}}
    assert client.post(URL, json=body).status_code == 200
