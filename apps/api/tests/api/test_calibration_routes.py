"""GET /api/calibration/backtest and /api/portfolio/backtest: static BACKTEST JSON or 404 no_backtest."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.forecast import calibrate
from tests.fixtures.report_card.seed import write_backtest


@pytest.fixture(autouse=True)
def backtest_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "backtest.json"
    monkeypatch.setattr(calibrate, "BACKTEST_PATH", path)
    return path


@pytest.mark.parametrize("url", ["/api/calibration/backtest", "/api/portfolio/backtest"])
def test_missing_file_is_404_no_backtest(client: TestClient, url: str) -> None:
    res = client.get(url)
    assert res.status_code == 404
    assert res.json()["code"] == "no_backtest"
    assert "scripts/backtest.py" in res.json()["detail"]


def test_calibration(client: TestClient, backtest_path: Path) -> None:
    write_backtest(backtest_path)
    body = client.get("/api/calibration/backtest").json()
    assert body["label"] == "Backtest"
    assert body["from"] == "2024-01-02"
    assert "from_" not in body
    assert (body["n"], body["brier"], body["brier_baseline"], body["skill_pct"]) == (1480, 0.2592, 0.25, -4)
    assert body["buckets"][-1] == {"lo": 70, "hi": None, "said_mid": 72, "happened_pct": 50.0, "n": 68}
    assert set(body["caveat"]) == {"en", "hi"}
    assert body["caveat"]["hi"]
    assert body["live_resolves_from"] == "2027-01-06"
    assert "mode" not in body  # only contract fields leave the API


def test_portfolio_backtest(client: TestClient, backtest_path: Path) -> None:
    write_backtest(backtest_path)
    body = client.get("/api/portfolio/backtest").json()
    assert body["label"] == "Backtest"
    assert body["from"] == "2024-01-01"
    assert (body["cagr_pct"], body["nifty_cagr_pct"], body["sharpe"]) == (1.9, 2.7, -0.59)
    assert body["equity"] == [{"date": "2024-01-01", "value": 1000000, "nifty": 1000000}]
    assert body["caveat"]["en"] == "Backtests can flatter."
