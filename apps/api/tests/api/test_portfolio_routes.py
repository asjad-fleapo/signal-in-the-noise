"""app/api/portfolio.py over HTTP on a seeded temp DB, prices monkeypatched: 200 / 422 / 409 bodies and headers."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.data import universe
from app.data.universe import IST
from app.domain.models import Portfolio
from app.main import DISCLAIMER
from app.services import portfolio as svc
from app.store.db import session
from tests.portfolio.seed import BASE, P_YES, closes, seed_run, trading_days

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)


@pytest.fixture(autouse=True)
def prices(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    svc.reset_cache()
    monkeypatch.setattr(svc, "load_closes", lambda tickers: closes([*P_YES, *tickers], trading_days(BASE, 2)))
    monkeypatch.setattr(universe, "now_ist", lambda: NOW)
    yield
    svc.reset_cache()


def trade_count() -> int:
    with session() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0])


def post(client: TestClient, **body: Any) -> Any:
    return client.post("/api/portfolio/paper-trades", json=body)


def test_get_portfolio_before_any_run_is_an_empty_book(client: TestClient) -> None:
    res = client.get("/api/portfolio")
    assert res.status_code == 200
    assert res.headers["X-Disclaimer"] == DISCLAIMER
    body = Portfolio.model_validate(res.json())
    assert (body.day, body.value, body.cash_pct, body.sharpe, body.sharpe_ready_in_days) == (
        0,
        1_000_000,
        100,
        None,
        20,
    )


def test_get_portfolio_after_a_run_adds_up(client: TestClient) -> None:
    seed_run()
    body = client.get("/api/portfolio").json()
    assert sum(h["weight_pct"] for h in body["holdings"]) + body["cash_pct"] == pytest.approx(100.0, abs=0.1)
    assert [m["key"] for m in body["limits"]] == ["position", "sector", "drawdown"]
    assert body["sharpe"] is None


def test_post_paper_trade_returns_the_book_and_the_queued_trade(client: TestClient) -> None:
    run_id = seed_run()
    res = post(client, ticker="TCS", target_weight_pct=5, forecast_id=universe.forecast_id(run_id, "TCS"))
    assert res.status_code == 200
    assert res.headers["X-Disclaimer"] == DISCLAIMER
    body = res.json()
    assert body["trade"]["ticker"] == "TCS"
    assert body["trade"]["to_pct"] == 5.0
    assert body["portfolio"]["trades"][0] == body["trade"]
    queued = body["portfolio"]["queued"][0]
    assert {k: queued[k] for k in ("ticker", "side", "from_pct", "to_pct", "fill_date")} == {
        "ticker": "TCS",
        "side": "add",
        "from_pct": 3.0,
        "to_pct": 5.0,
        "fill_date": "2026-12-10",
    }


def test_post_over_the_position_limit_is_422_with_the_most_allowed(client: TestClient) -> None:
    run_id = seed_run()
    client.get("/api/portfolio")
    before = trade_count()
    res = post(client, ticker="INFY", target_weight_pct=12, forecast_id=universe.forecast_id(run_id, "INFY"))
    assert res.status_code == 422
    assert res.json() == {
        "code": "limit_position",
        "detail": "One stock can be at most 10% of practice money, so Infosys can go up to 10%.",
        "max_allowed_pct": 10.0,
    }
    assert trade_count() == before


def test_post_with_a_stale_forecast_is_409(client: TestClient) -> None:
    first = seed_run()
    seed_run()
    res = post(client, ticker="TCS", target_weight_pct=3, forecast_id=universe.forecast_id(first, "TCS"))
    assert res.status_code == 409
    assert res.json()["code"] == "stale_forecast"


def test_post_before_any_run_is_404(client: TestClient) -> None:
    res = post(client, ticker="TCS", target_weight_pct=3, forecast_id="F-0001")
    assert (res.status_code, res.json()["code"]) == (404, "no_run_yet")


@pytest.mark.parametrize(
    "body",
    [
        {"ticker": "TCS", "target_weight_pct": 5, "forecast_id": "F-0001", "broker": "x"},  # no real-order fields
        {"ticker": "TCS", "target_weight_pct": 5, "forecast_id": "F-0001", "amount_inr": 50000},
        {"ticker": "GME", "target_weight_pct": 5, "forecast_id": "F-0001"},  # outside the universe
        {"ticker": "TCS", "target_weight_pct": 101, "forecast_id": "F-0001"},
        {"ticker": "TCS", "target_weight_pct": -1, "forecast_id": "F-0001"},
        {"ticker": "TCS", "target_weight_pct": 5, "forecast_id": "1; DROP TABLE trades"},
        {"ticker": "TCS", "target_weight_pct": 5},
    ],
)
def test_post_rejects_bad_input_before_touching_the_book(client: TestClient, body: dict[str, Any]) -> None:
    seed_run()
    res = client.post("/api/portfolio/paper-trades", json=body)
    assert res.status_code == 422
    assert trade_count() == 0
