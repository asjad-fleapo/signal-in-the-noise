"""GET /api/export/*: CSV attachments with the exact header, and the README markdown block."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.forecast import calibrate
from tests.fixtures.report_card.seed import seed_book, seed_run, write_backtest

HEADER = (
    "forecast_id,run_id,ticker,question,p_yes,band_lo,band_hi,version,reason,committed_at_ist,resolves_on,"
    "status,outcome,source_count"
)


@pytest.fixture(autouse=True)
def backtest_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "backtest.json"
    monkeypatch.setattr(calibrate, "BACKTEST_PATH", path)
    return path


def test_forecasts_csv_download(client: TestClient) -> None:
    seed_run()
    res = client.get("/api/export/forecasts.csv")
    assert res.status_code == 200
    assert res.headers["content-type"] == "text/csv; charset=utf-8"
    assert res.headers["content-disposition"] == 'attachment; filename="forecasts.csv"'
    assert res.text.splitlines()[0] == HEADER
    rows = list(csv.DictReader(io.StringIO(res.text)))
    assert len(rows) == 44
    assert rows[0]["forecast_id"] == "F-0281"
    assert rows[1]["version"] == "2"


def test_forecasts_csv_run_selection(client: TestClient) -> None:
    seed_run()
    assert len(client.get("/api/export/forecasts.csv", params={"run": "all"}).text.splitlines()) == 45
    assert client.get("/api/export/forecasts.csv", params={"run": "8"}).text.splitlines() == [HEADER]
    assert len(client.get("/api/export/forecasts.csv", params={"run": "7"}).text.splitlines()) == 45
    assert client.get("/api/export/forecasts.csv", params={"run": "../etc"}).status_code == 422


def test_portfolio_csv_download(client: TestClient) -> None:
    seed_book()
    res = client.get("/api/export/portfolio.csv")
    assert res.status_code == 200
    assert res.headers["content-disposition"] == 'attachment; filename="portfolio.csv"'
    lines = res.text.splitlines()
    assert lines[0] == "date,ticker,weight_pct,qty,price,value,cash_pct,portfolio_value,nifty_value"
    assert len(lines) == 1 + 6


def test_readme_block(client: TestClient, backtest_path: Path) -> None:
    seed_run()
    write_backtest(backtest_path)
    res = client.get("/api/export/readme")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/markdown")
    assert res.text.startswith("## Forecast outputs (run #7,")
    assert "BACKTEST (2 Jan 2024 – 6 Oct 2026" in res.text
