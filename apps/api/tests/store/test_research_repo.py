"""research_repo: round trip, version lookup across runs, current docs per ticker, claim helpers, used_in."""

from __future__ import annotations

from app.citations.store import used_in
from app.domain.models import Research
from app.store import research_repo
from app.store.db import session
from tests.fixtures.readapi import add_doc_source, claim, current_forecast, doc, receipt, revise, seed, store


def _get(ticker: str, version: int | None = None) -> Research | None:
    with session() as conn:
        return research_repo.get_research(conn, ticker, version)


def test_round_trip_keeps_every_field() -> None:
    seed()
    stored = _get("HDFCBANK")
    assert stored is not None
    store(stored)  # writing the same key again replaces it in place
    again = _get("HDFCBANK")
    assert again == stored
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM research").fetchone()[0] == 1


def test_missing_ticker_is_none() -> None:
    assert _get("HDFCBANK") is None
    assert _get("HDFCBANK", 1) is None


def test_version_lookup_and_latest() -> None:
    seed()
    v1 = _get("HDFCBANK")
    assert v1 is not None
    assert v1.forecast is not None
    revise("HDFCBANK")
    v2 = v1.model_copy(update={"forecast": current_forecast("HDFCBANK")})
    store(v2)
    assert research_repo.version_of(v2) == 2
    assert _get("HDFCBANK") == v2
    assert _get("HDFCBANK", 1) == v1
    assert _get("HDFCBANK", 2) == v2
    assert _get("HDFCBANK", 3) is None


def test_older_runs_leftover_version_is_not_served() -> None:
    """Run 1 had v1 and v2; run 2 writes a new v1. Asking for v2 must not return run 1's document."""
    seed()
    old_v1 = _get("HDFCBANK")
    assert old_v1 is not None
    assert old_v1.forecast is not None
    revise("HDFCBANK")
    store(old_v1.model_copy(update={"forecast": current_forecast("HDFCBANK")}))
    new_forecast = old_v1.forecast.model_copy(update={"id": "F-0081", "run_id": 2})
    store(old_v1.model_copy(update={"run_id": 2, "forecast": new_forecast}))
    latest = _get("HDFCBANK")
    assert latest is not None
    assert latest.run_id == 2
    assert _get("HDFCBANK", 2) is None


def test_version_of_without_forecast_is_one_and_lookup_tolerates_it() -> None:
    seed()
    plain = doc("ITC")  # a failed stock: no forecast yet
    assert research_repo.version_of(plain) == 1
    store(plain, doc("ITC", forecast=current_forecast("ITC").model_copy(update={"version": 2})))
    assert _get("ITC", 1) == plain


def test_current_research_is_latest_per_ticker() -> None:
    store(doc("ITC", run_id=1), doc("ITC", run_id=3), doc("TCS", run_id=2))
    with session() as conn:
        current = research_repo.current_research(conn)
    assert [(d.ticker, d.run_id) for d in current] == [("ITC", 3), ("TCS", 2)]


def test_claim_helpers_dedupe_and_filter() -> None:
    d = doc(
        "ITC",
        findings=[claim("c_01", agent="research"), claim("c_02", "cut", ())],
        claims=[
            claim("c_01", agent="research"),  # repeated id is counted once
            claim("c_03", "reworded"),
            claim("c_04", "opinion", ()),
            claim("c_05", "supported", ()),  # a "supported" claim with no receipt is not published
        ],
    )
    assert [c.id for c in research_repo.all_claims(d)] == ["c_01", "c_02", "c_03", "c_04", "c_05"]
    assert [c.id for c in research_repo.published_claims(d)] == ["c_01", "c_03"]
    summary = research_repo.support_summary(d)
    assert summary.model_dump() == {"total": 5, "supported": 2, "reworded": 1, "opinion": 1, "cut": 1}


def test_used_in_counts_published_claims_across_tickers() -> None:
    src = add_doc_source("Deposits at private banks grew 12% in November, faster than loans.")
    pid = f"{src.id}:p0:c1"
    hdfc_claims = [claim("c_01"), claim("c_02", "reworded"), claim("c_03", "cut", ())]
    icici_claims = [claim("c_01", receipts=("S3",)), claim("c_09", receipts=("S1",))]  # S1 is not this source here
    store(
        doc("HDFCBANK", receipts=[receipt(src)], claims=hdfc_claims),
        doc("ICICIBANK", receipts=[receipt(src, "S3")], claims=icici_claims),
    )
    assert used_in(pid) == 3
    assert used_in("src_other:p0:c1") == 0
