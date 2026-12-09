"""services.research: universe check, ledger reconciliation, recounts, offset repair, calibration note, holding."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.errors import ApiError
from app.services import research as svc
from app.store.db import session
from tests.fixtures.readapi import add_doc_source, claim, current_forecast, doc, receipt, revise, seed, store

BACKTEST: dict[str, Any] = {
    "calibration": {"buckets": [{"lo": 50, "hi": 60, "said_mid": 55, "happened_pct": 53.5, "n": 120}]}
}


def _code(exc: pytest.ExceptionInfo[ApiError]) -> tuple[int, str]:
    return exc.value.status, exc.value.code


def test_unknown_ticker_and_empty_db() -> None:
    with pytest.raises(ApiError) as exc:
        svc.get_research("XYZ")
    assert _code(exc) == (404, "unknown_ticker")
    with pytest.raises(ApiError) as exc:
        svc.get_research("hdfcbank")  # tickers are exact, upper case
    assert _code(exc) == (404, "unknown_ticker")
    with pytest.raises(ApiError) as exc:
        svc.get_research("HDFCBANK")
    assert _code(exc) == (404, "no_run_yet")


def test_unknown_version_once_research_exists() -> None:
    seed()
    with pytest.raises(ApiError) as exc:
        svc.get_research("HDFCBANK", 5)
    assert _code(exc) == (404, "unknown_version")
    with pytest.raises(ApiError) as exc:
        svc.get_research("ITC", 1)  # in the universe, but the seed wrote no document for it
    assert _code(exc) == (404, "no_run_yet")


def test_latest_document_uses_the_ledger_forecast() -> None:
    seed()
    out = svc.get_research("HDFCBANK")
    assert out.status == "ready"
    assert out.forecast == current_forecast("HDFCBANK")
    assert out.support.model_dump() == {"total": 11, "supported": 8, "reworded": 1, "opinion": 1, "cut": 1}
    assert {r.label: r.used_in for r in out.receipts} == {"S1": 2, "S2": 1, "S3": 2, "S4": 2, "S5": 2, "S6": 2}


def test_revision_without_new_document_marks_it_stale() -> None:
    seed()
    revise("HDFCBANK")
    out = svc.get_research("HDFCBANK")
    assert out.status == "stale"
    assert out.forecast is not None
    assert out.forecast.version == 1


def test_version_two_gets_prev_and_version_one_is_stale() -> None:
    seed()
    v1 = svc.get_research("HDFCBANK")
    revise("HDFCBANK")
    store(v1.model_copy(update={"forecast": current_forecast("HDFCBANK")}))
    latest = svc.get_research("HDFCBANK")
    assert latest.status == "ready"
    assert latest.forecast is not None
    assert latest.forecast.version == 2
    assert latest.forecast.prev is not None
    assert latest.forecast.prev.version == 1
    old = svc.get_research("HDFCBANK", 1)
    assert old.status == "stale"
    assert old.forecast is not None
    assert old.forecast.version == 1


def test_running_document_is_not_relabelled_stale() -> None:
    seed()
    forecast = current_forecast("ITC").model_copy(update={"id": "F-9999"})
    store(doc("ITC", forecast=forecast, status="running"))
    assert svc.get_research("ITC").status == "running"


def test_document_without_forecast() -> None:
    store(doc("ITC"))
    out = svc.get_research("ITC")
    assert out.forecast is None
    assert out.calibration_note.model_dump() == {"bucket": "n/a", "said_mid": 0, "happened_pct": 0.0, "n": 0}


def test_calibration_note_from_backtest_or_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    seed()
    forecast = current_forecast("HDFCBANK")
    monkeypatch.setattr(svc, "read_backtest", lambda: BACKTEST)
    expected = {"bucket": "50–60", "said_mid": 55, "happened_pct": 53.5, "n": 120}
    assert svc.calibration_note(forecast).model_dump() == expected
    monkeypatch.setattr(svc, "read_backtest", lambda: None)
    note = svc.calibration_note(forecast.model_copy(update={"p_yes": 62}))
    assert note.model_dump() == {"bucket": "60–65", "said_mid": 62, "happened_pct": 0.0, "n": 0}


def test_holding_from_positions_and_book_value() -> None:
    store(doc("ITC"))  # price 100
    assert svc.get_research("ITC").holding is None
    with session() as conn:
        conn.execute("INSERT INTO positions (ticker, qty, avg_price) VALUES ('ITC', 500, 90)")
    holding = svc.get_research("ITC").holding
    assert holding is not None
    assert holding.model_dump() == {"weight_pct": 5.0, "value": 50000}
    with session() as conn:
        conn.execute("INSERT INTO equity (date, value, nifty) VALUES ('2026-12-10', 500000, 1)")
    holding = svc.get_research("ITC").holding
    assert holding is not None
    assert holding.weight_pct == 10.0
    with session() as conn:
        conn.execute("UPDATE positions SET qty = 0 WHERE ticker = 'ITC'")
    assert svc.get_research("ITC").holding is None


def test_bad_offsets_are_repaired_or_cleared() -> None:
    src = add_doc_source("Deposits at private banks grew 12% in November, faster than loans.")
    good = receipt(src, "S1", "grew 12%")
    shifted = good.model_copy(update={"passage": good.passage.model_copy(update={"quote_start": 0, "quote_end": 8})})
    missing = good.model_copy(
        update={"label": "S2", "passage": good.passage.model_copy(update={"quote": "not in the text"})}
    )
    store(doc("ITC", receipts=[shifted, missing], claims=[claim("c_01", receipts=("S1", "S2"))]))
    out = {r.label: r.passage for r in svc.get_research("ITC").receipts}
    assert out["S1"].text[out["S1"].quote_start : out["S1"].quote_end] == "grew 12%"
    assert (out["S2"].quote, out["S2"].quote_start, out["S2"].quote_end) == ("", 0, 0)
