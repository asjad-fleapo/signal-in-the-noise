"""Builders for the research read API tests (#11): a seeded temp DB and small hand-made research documents.

`seed()` runs the real dev seed (scripts/seed_demo.py) into the per-test database, so the endpoint tests
exercise the same 40-forecast run and HDFCBANK document a developer sees. `doc()` builds a minimal
contract `Research` that cites a passage of a stored source, for edge cases the seed does not cover.
"""

from __future__ import annotations

from datetime import datetime

from app.citations.store import add_source, get_passages
from app.data.universe import IST
from app.domain.models import Claim, Forecast, Lang, Passage, Receipt, Research, Source, SupportSummary
from app.forecast.calibrate import Shrink
from app.store import ledger, research_repo
from app.store.db import session
from scripts import seed_demo

SEED_AT = datetime(2026, 12, 9, 15, 30, tzinfo=IST)
DEMO_SOURCE = "src_hdfcbank_q2fy27"


def seed() -> seed_demo.SeedReport:
    """The dev demo seed at a fixed time: run 1, 40 forecasts, HDFCBANK research."""
    return seed_demo.seed(SEED_AT)


def add_doc_source(text: str, slug: str = "note") -> Source:
    """A verified one-page source holding `text`."""
    return add_source(
        kind="news",
        issuer="test",
        slug=slug,
        title=f"Test {slug}",
        publisher="Test desk",
        url="https://example.com/a",
        published_at="2026-12-08",
        pages=[text],
        trust="verified",
        trust_reason="test",
    )


def receipt(source: Source, label: str = "S1", quote: str | None = None, chunk: int = 0) -> Receipt:
    """A receipt over the `chunk`-th passage of `source`, quoting `quote` (default: the whole passage)."""
    stored = get_passages(source.id)[chunk]
    q = quote if quote is not None else stored["text"]
    start = stored["text"].find(q)
    passage = Passage(
        id=stored["id"],
        source_id=source.id,
        page=stored["page"],
        text=stored["text"],
        quote=q,
        quote_start=start,
        quote_end=start + len(q),
    )
    plain: dict[Lang, str] = {"en": "plain words", "hi": "सरल शब्द"}
    return Receipt(label=label, chip="Test, p.1", passage=passage, source=source, plain=plain, used_in=0)


def claim(cid: str, support: str = "supported", receipts: tuple[str, ...] = ("S1",), agent: str = "bull") -> Claim:
    return Claim.model_validate(
        {"id": cid, "agent": agent, "text": f"claim {cid}", "support": support, "receipts": list(receipts)}
    )


def doc(
    ticker: str,
    *,
    run_id: int = 1,
    receipts: list[Receipt] | None = None,
    findings: list[Claim] | None = None,
    claims: list[Claim] | None = None,
    forecast: Forecast | None = None,
    status: str = "ready",
) -> Research:
    """A minimal research document; `support` is left at zeros so tests can see the service recount it."""
    return Research.model_validate(
        {
            "ticker": ticker,
            "name": ticker.title(),
            "sector": "Banking",
            "price": 100.0,
            "change_pct": 0.5,
            "run_id": run_id,
            "status": status,
            "generated_at": "2026-12-09T15:30:00+05:30",
            "findings": findings or [],
            "turns": [],
            "claims": claims or [],
            "forecast": forecast,
            "receipts": receipts or [],
            "support": SupportSummary(total=0, supported=0, reworded=0, opinion=0, cut=0),
            "calibration_note": {"bucket": "n/a", "said_mid": 0, "happened_pct": 0.0, "n": 0},
        }
    )


def store(*docs: Research) -> None:
    with session() as conn:
        for d in docs:
            research_repo.put_research(conn, d)


def revise(ticker: str, *, p_raw: int = 70, reason: str = "RBI shock 15:42") -> None:
    """Add version 2 of `ticker`'s forecast in the latest run (as a shock would)."""
    with session() as conn:
        current = next(f for f in ledger.current_forecasts(conn) if f.ticker == ticker)
        ledger.insert_revision(
            conn,
            current.id,
            run_id=current.run_id,
            p_raw=p_raw,
            p_bull=None,
            p_bear=None,
            source_count=current.source_count + 1,
            reason=reason,
            k=Shrink(),
            committed_at=datetime(2026, 12, 10, 15, 42, tzinfo=IST),
        )


def current_forecast(ticker: str) -> Forecast:
    with session() as conn:
        return next(f for f in ledger.current_forecasts(conn) if f.ticker == ticker)
