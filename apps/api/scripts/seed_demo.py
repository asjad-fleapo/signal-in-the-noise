"""Dev-only demo seed: one `fixture` run with 40 version-1 forecasts and a full HDFCBANK research document.

Run from apps/api: `../../scripts/py -m scripts.seed_demo`. It lets the web screens work before the first
real run. Honesty rules:
- the run's model is `fixture` and its data source says "Bundled fixtures (demo seed)";
- p_raw comes from the bundled 20-day prices (stock vs NIFTY 50 return), not from a model;
- the HDFCBANK claims are hand-written over the real Q2 FY27 filing in fixtures/filings, and every quote
  must be an exact substring of its stored passage, or the seed stops;
- it refuses to run on Render or against a database outside apps/api/var or the temp folder.
It is not part of any deploy (render.yaml never runs it), and it does nothing if a run already exists.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.citations.store import add_source, get_passages
from app.core.config import API_ROOT
from app.data import universe
from app.data.fetch import FIXTURES_DIR, SNAPSHOT_REASON, file_key
from app.data.prices import Close, load_fixture_closes, pct_return
from app.domain.models import Claim, Forecast, Passage, Receipt, Research, Source, SupportSummary, Turn, Verdict
from app.forecast.calibrate import load_shrink
from app.services.research import calibration_note
from app.store import ledger, research_repo
from app.store.db import db_path, init_db, session

log = logging.getLogger("scripts.seed_demo")

DEMO_DIR = FIXTURES_DIR / "demo"
DEMO_TICKER = "HDFCBANK"
DEMO_SLUG = "q2fy27"
WINDOW = 20  # trading days for the price signal
SIGNAL_GAIN = 2  # p_raw points per percentage point of 20-day excess return
SIGNAL_CAP = 20  # p_raw stays within 50 ± this
OTHER_SOURCE_COUNT = 3  # filing, price card, news: what a run reads for each stock
MODEL = {"provider": "fixture", "model": "fixture"}
DATA_SOURCES = ["Bundled fixtures (demo seed)"]


class SeedRefusedError(RuntimeError):
    """The seed will not run here (production environment or a database outside the dev folders)."""


@dataclass(frozen=True)
class SeedReport:
    run_id: int | None
    forecasts: int
    source_id: str | None
    skipped: bool


def check_safe(path: Path, env: dict[str, str] | None = None) -> None:
    """Refuse on Render (`RENDER` is set there) or for a database outside apps/api/var and the temp folder."""
    environ = os.environ if env is None else env
    if environ.get("RENDER") or environ.get("APP_ENV", "").lower() == "production":
        raise SeedRefusedError("refusing to seed demo data in a production environment")
    resolved = path.resolve()
    allowed = [(API_ROOT / "var").resolve(), Path(tempfile.gettempdir()).resolve()]
    if not any(resolved.is_relative_to(root) for root in allowed):
        raise SeedRefusedError(f"refusing to seed {resolved}: DB_PATH must be under apps/api/var or the temp folder")


def p_raw_for(ticker: str, nifty: list[Close]) -> tuple[int, float]:
    """(p_raw, last close) from the bundled prices: 50 + 2 × (20-day stock return − NIFTY return), capped.

    Without enough history the stock gets a coin-flip 50 (and a base close of 1 if it has no prices at all).
    """
    closes = load_fixture_closes(file_key(ticker))
    if len(closes) <= WINDOW or len(nifty) <= WINDOW:
        return 50, closes[-1]["close"] if closes else 1.0
    excess = pct_return(closes, WINDOW) - pct_return(nifty, WINDOW)
    return 50 + round(max(-SIGNAL_CAP, min(SIGNAL_CAP, SIGNAL_GAIN * excess))), closes[-1]["close"]


def suggested_weight(p_yes: int) -> float:
    """Position size from the chance (logic/portfolio-and-risk.md §1): 0 below 52, then gently up to 10%."""
    return 0.0 if p_yes < 52 else round(min(10.0, 1.5 + 0.375 * (p_yes - 50)), 1)


def weight_reason(p_yes: int, weight: float) -> str:
    if weight == 0:
        return f"{p_yes} in 100 is too close to a coin flip, so no practice money."
    return f"{p_yes} in 100 is a modest edge, so a modest size: {weight:g}% of practice money."


def _receipts(recipe: dict[str, Any], source: Source) -> list[Receipt]:
    passages = {p["id"]: p for p in get_passages(source.id)}
    out = []
    for r in recipe["receipts"]:
        stored = passages[f"{source.id}:{r['passage']}"]
        start = stored["text"].find(r["quote"])
        if start < 0:
            raise ValueError(f"{r['label']}: quote is not in passage {stored['id']}")
        passage = Passage(
            id=stored["id"],
            source_id=source.id,
            page=stored["page"],
            text=stored["text"],
            quote=r["quote"],
            quote_start=start,
            quote_end=start + len(r["quote"]),
        )
        out.append(
            Receipt(label=r["label"], chip=r["chip"], passage=passage, source=source, plain=r["plain"], used_in=0)
        )
    return out


def build_research(recipe: dict[str, Any], source: Source, forecast: Forecast, change_pct: float) -> Research:
    """The demo `Research` for the recipe's ticker, with offsets found in the stored passages."""
    stock = universe.get(recipe["ticker"])
    weight = suggested_weight(forecast.p_yes)
    doc = Research(
        ticker=stock.ticker,
        name=stock.name,
        sector=stock.sector,
        price=forecast.price,
        change_pct=change_pct,
        run_id=forecast.run_id,
        status="ready",
        generated_at=forecast.committed_at,
        findings=[Claim.model_validate(c) for c in recipe["findings"]],
        turns=[Turn.model_validate(t) for t in recipe["turns"]],
        claims=[Claim.model_validate(c) for c in recipe["claims"]],
        verdict=Verdict(
            **recipe["verdict"],
            suggested_weight_pct=weight,
            suggested_weight_reason=weight_reason(forecast.p_yes, weight),
        ),
        forecast=forecast,
        receipts=_receipts(recipe, source),
        support=SupportSummary(total=0, supported=0, reworded=0, opinion=0, cut=0),  # counted just below
        calibration_note=calibration_note(forecast),
    )
    return doc.model_copy(update={"support": research_repo.support_summary(doc)})


def _add_filing(ticker: str) -> Source:
    item = json.loads((FIXTURES_DIR / "filings" / ticker / "results.json").read_text(encoding="utf-8"))[0]
    return add_source(
        kind=item["kind"],
        issuer=ticker,
        slug=DEMO_SLUG,
        title=item["title"],
        publisher=item["publisher"],
        url=item["url"],
        published_at=item["published_at"],
        pages=item["pages"],
        paged=bool(item.get("paged")),
        trust="verified",
        trust_reason=SNAPSHOT_REASON,
        fetched_at=item.get("fetched_at"),
    )


def seed(now: datetime | None = None) -> SeedReport:
    """Write the demo run, its 40 forecasts and the HDFCBANK research. A no-op when any run exists."""
    check_safe(db_path())
    init_db()
    with session() as conn:
        if conn.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
            return SeedReport(run_id=None, forecasts=0, source_id=None, skipped=True)
    recipe = json.loads((DEMO_DIR / f"{DEMO_TICKER.lower()}_research.json").read_text(encoding="utf-8"))
    source = _add_filing(DEMO_TICKER)
    at = now or universe.now_ist()
    nifty = load_fixture_closes("NSEI")
    rows: list[ledger.NewForecast] = []
    change = 0.0
    for index, stock in enumerate(universe.UNIVERSE):
        p_raw, close = p_raw_for(stock.ticker, nifty)
        count = len(recipe["receipts"]) if stock.ticker == DEMO_TICKER else OTHER_SOURCE_COUNT
        rows.append(
            ledger.NewForecast(
                index, stock.ticker, stock.name, stock.sector, p_raw, None, None, count, close, nifty[-1]["close"]
            )
        )
    with session() as conn:
        stamp = ledger.ist_iso(at)
        cur = conn.execute(
            "INSERT INTO runs (kind, status, started_at, committed_at, resolves_on, stocks_done, stocks_total,"
            " model_json, data_sources_json, cost_json) VALUES ('full', 'done', ?, ?, ?, ?, ?, ?, ?, '{}')",
            (
                stamp,
                stamp,
                ledger.resolves_on(at).isoformat(),
                len(rows),
                len(rows),
                json.dumps(MODEL),
                json.dumps(DATA_SOURCES),
            ),
        )
        run_id = int(cur.lastrowid or 0)
        ledger.insert_v1_batch(conn, run_id, rows, k=load_shrink(), committed_at=at)
        forecast = next(f for f in ledger.current_forecasts(conn, run_id) if f.ticker == DEMO_TICKER)
        closes = load_fixture_closes(DEMO_TICKER)
        if len(closes) > 1:
            change = pct_return(closes, 1)
        research_repo.put_research(conn, build_research(recipe, source, forecast, change))
    return SeedReport(run_id=run_id, forecasts=len(rows), source_id=source.id, skipped=False)


def main() -> int:
    """Seed and log what happened; exit 2 when refused."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        report = seed()
    except SeedRefusedError as exc:
        log.error("seed_demo: %s", exc)
        return 2
    if report.skipped:
        log.info("seed_demo: a run already exists; nothing written")
    else:
        log.info("seed_demo: run %s (model 'fixture'), %d forecasts", report.run_id, report.forecasts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
