"""Runs: start a full run, commit what it found, and read runs back (api-contract.md §3–5, pipeline.md §8).

- `start_guarded(tickers, token)` is what `POST /api/runs` calls: it checks the spend guard first (the
  owner's run token, then one run at a time, the cooldown between full runs and the daily ₹ cap; see
  `app.services.spend_guard`), then calls `start_run`.
- `start_run(tickers)` inserts a `queued` row and starts the run in the background. One run at a time:
  a second start while one is going is a 409 `run_in_progress`.
- `execute` drives `app.agents.orchestrator.run_full`, then `commit_run` writes, in ONE transaction, the
  ledger rows (40 version-1 rows sharing one `committed_at`; for a re-run of chosen tickers, a new
  version of each one's current forecast), the research documents and the run's status, cost, stages
  and log. A failure while committing rolls everything back and the run ends `failed`. Then the paper
  book is rebuilt.
- Progress goes to the event bus under the run id; `events(run_id)` is what the SSE route streams.
- Every figure on a run (calls, tokens, ₹, seconds, stages) is measured from `llm_calls` and the clock.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.agents import orchestrator
from app.agents import pack as packs
from app.agents.orchestrator import Recorder, RunOutcome, StockResult
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.events import bus
from app.data import universe
from app.domain.models import (
    Cost,
    Forecast,
    LogLine,
    ModelInfo,
    Research,
    Run,
    RunShock,
    Stage,
    SupportSummary,
    Verdict,
)
from app.forecast.calibrate import load_shrink
from app.portfolio import sizing
from app.services import portfolio as portfolio_service
from app.services import spend_guard
from app.services.research import calibration_note
from app.store import ledger, research_repo
from app.store.db import session

logger = logging.getLogger(__name__)

MAX_LIST = 50
FINISHED = ("done", "partial", "failed")
NO_SUPPORT = SupportSummary(total=0, supported=0, reworded=0, opinion=0, cut=0)


class RunInProgressError(ApiError):
    """409: a run is already going."""

    def __init__(self) -> None:
        super().__init__(409, "run_in_progress", "A run is already going. Follow it, or start again when it ends.")


def _no_run_yet() -> ApiError:
    return ApiError(404, "no_run_yet", "No research run has finished yet.")


def _unknown_run(run_id: int) -> ApiError:
    return ApiError(404, "unknown_run", f"There is no run {run_id}.")


@dataclass
class _State:
    """The one run allowed at a time, its background task and its live recorder."""

    active: int | None = None
    starting: bool = False
    tasks: dict[int, asyncio.Task[str]] = field(default_factory=dict)
    live: dict[int, Recorder] = field(default_factory=dict)


_state = _State()


def reset() -> None:
    """Forget in-memory run state (tests)."""
    global _state
    _state = _State()


def active_run() -> int | None:
    """The id of the run in progress, if any."""
    return _state.active


# ---------- the runs table ----------


def _model() -> ModelInfo:
    llm = get_settings().llm
    return ModelInfo(provider=llm.provider, model=llm.model)


def _insert_run(total: int, at: datetime) -> int:
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO runs (kind, status, started_at, resolves_on, stocks_total, model_json, data_sources_json,"
            " cost_json) VALUES ('full', 'queued', ?, ?, ?, ?, '[]', '{}')",
            (
                ledger.ist_iso(at),
                ledger.resolves_on(at).isoformat(),
                total,
                _model().model_dump_json(),
            ),
        )
        return int(cur.lastrowid or 0)


def _set_status(run_id: int, status: str) -> None:
    with session() as conn:
        conn.execute("UPDATE runs SET status = ? WHERE id = ?", (status, run_id))


def _record(conn: sqlite3.Connection, run_id: int, status: str, rec: Recorder, outcome: RunOutcome | None) -> None:
    """Write the run's final status, measured cost, stages and log (and committed_at unless it failed)."""
    committed = None if status == "failed" else universe.now_ist().isoformat(timespec="seconds")
    conn.execute(
        "UPDATE runs SET status = ?, committed_at = COALESCE(?, committed_at), stocks_done = ?,"
        " data_sources_json = ?, cost_json = ?, stages_json = ?, log_json = ? WHERE id = ?",
        (
            status,
            committed,
            outcome.stocks_done if outcome and status != "failed" else 0,
            json.dumps(outcome.data_sources if outcome else []),
            rec.cost().model_dump_json(),
            json.dumps([s.model_dump(mode="json") for s in rec.stages()]),
            json.dumps([line.model_dump(mode="json") for line in rec.log]),
            run_id,
        ),
    )


def _fail(run_id: int, rec: Recorder, outcome: RunOutcome | None) -> None:
    with session() as conn:
        _record(conn, run_id, "failed", rec, outcome)


# ---------- commit ----------


def _verdict(result: StockResult, p_yes: int) -> Verdict:
    judged = result.verdict is not None and result.judge is not None
    return Verdict(
        text=result.verdict.text if result.verdict and judged else result.note,
        receipts=result.verdict.receipts if result.verdict and judged else [],
        for_points=result.judge.for_points if result.judge else [],
        against_points=result.judge.against_points if result.judge else [],
        suggested_weight_pct=sizing.size(p_yes),
        suggested_weight_reason=sizing.size_reason(p_yes),
    )


def build_research(result: StockResult, forecast: Forecast, run_id: int, generated_at: str) -> Research:
    """The research document for one stock, from its published claims (or the fallback) and its forecast."""
    stock = universe.get(result.ticker)
    pub = result.published
    return Research(
        ticker=stock.ticker,
        name=stock.name,
        sector=stock.sector,
        price=forecast.price,
        change_pct=forecast.change_pct,
        run_id=run_id,
        status="failed" if result.outcome in ("error", "skipped") else "ready",
        generated_at=generated_at,
        findings=pub.findings if pub else [],
        turns=pub.turns if pub else [],
        claims=pub.claims if pub else [],
        verdict=_verdict(result, forecast.p_yes),
        forecast=forecast,
        receipts=pub.receipts if pub else [],
        support=pub.support if pub else NO_SUPPORT,
        excluded_items=list(result.excluded),
        calibration_note=calibration_note(forecast),
    )


def _new_rows(outcome: RunOutcome) -> list[ledger.NewForecast]:
    book = outcome.prices
    rows: list[ledger.NewForecast] = []
    for r in outcome.results:
        quote = book.quotes.get(r.ticker) if book else None
        if quote is None or book is None or book.nifty_close <= 0:
            logger.warning("no base price for %s: it gets no forecast in this run", r.ticker)
            continue
        stock = universe.get(r.ticker)
        rows.append(
            ledger.NewForecast(
                universe.TICKERS.index(r.ticker), r.ticker, stock.name, stock.sector, r.p_raw, r.p_bull, r.p_bear,
                r.source_count, quote.close, book.nifty_close,
            )
        )  # fmt: skip
    return rows


def _revise(conn: sqlite3.Connection, run_id: int, base_run: int, outcome: RunOutcome, at: datetime) -> None:
    """A re-run of chosen tickers adds a version to each one's current forecast (the ledger is append-only)."""
    current = {f.ticker: f for f in ledger.current_forecasts(conn, base_run)}
    reason = f"Re-run {at.astimezone(universe.IST):%H:%M}"
    for r in outcome.results:
        forecast = current.get(r.ticker)
        if forecast is None:
            continue
        try:
            ledger.insert_revision(
                conn, forecast.id, run_id=run_id, p_raw=r.p_raw, p_bull=r.p_bull, p_bear=r.p_bear,
                source_count=r.source_count, reason=reason, k=load_shrink(), committed_at=at,
            )  # fmt: skip
        except ledger.LedgerError as exc:
            logger.warning("run %s: %s not revised: %s", run_id, r.ticker, exc)


def commit_run(run_id: int, outcome: RunOutcome, rec: Recorder, *, rerun: bool, now: datetime | None = None) -> int:
    """Write the run in one transaction: ledger rows, research documents, run status. Returns the forecasts' run.

    For a full run that is this run (40 version-1 rows, one `committed_at`). For a re-run of chosen
    tickers after an earlier run, it is the earlier run, whose forecasts gain a version each.
    """
    at = now or universe.now_ist()
    stamp = ledger.ist_iso(at)
    quotes = {t: (q.close, q.change_pct) for t, q in (outcome.prices.quotes.items() if outcome.prices else [])}
    with session() as conn:
        base_run = ledger.latest_run_id(conn) if rerun else None
        if base_run is not None:
            _revise(conn, run_id, base_run, outcome, at)
            forecast_run = base_run
        else:
            ledger.insert_v1_batch(conn, run_id, _new_rows(outcome), k=load_shrink(), committed_at=at)
            forecast_run = run_id
        forecasts = {f.ticker: f for f in ledger.current_forecasts(conn, forecast_run, quotes)}
        written = 0
        for result in outcome.results:
            forecast = forecasts.get(result.ticker)
            if forecast is not None and forecast.committed_at == stamp:
                research_repo.put_research(conn, build_research(result, forecast, run_id, stamp))
                written += 1
        rec.say(f"Saved {written} forecasts and research documents (run {outcome.status}).")
        _record(conn, run_id, outcome.status, rec, outcome)
    return forecast_run


# ---------- start and execute ----------


def is_full(tickers: Sequence[str] | None) -> bool:
    """A run of every stock: no list, or a list naming all of them."""
    return tickers is None or len(set(tickers)) >= universe.UNIVERSE_SIZE


async def start_guarded(tickers: Sequence[str] | None, token: str | None) -> int:
    """Start a run only for the owner, one at a time, after the cooldown and under today's ₹ cap.

    401/403 from the token check, 409 `run_in_progress`, 429 `run_cooldown` (full runs only) or 429
    `daily_spend_cap`; nothing is written or spent before all of them pass.
    """
    spend_guard.check_run_token(token)
    if _state.active is not None or _state.starting:
        raise RunInProgressError()
    if is_full(tickers):
        await asyncio.to_thread(spend_guard.check_run_cooldown)
    await asyncio.to_thread(spend_guard.check_daily_cap)
    return await start_run(tickers)


async def start_run(tickers: Sequence[str] | None = None, *, fetchers: packs.Fetchers | None = None) -> int:
    """Insert a queued run and start it in the background (202). `tickers` re-runs just those stocks."""
    if _state.active is not None or _state.starting:
        raise RunInProgressError()
    names = list(dict.fromkeys(tickers)) if tickers else list(universe.TICKERS)
    _state.starting = True
    try:
        run_id = await asyncio.to_thread(_insert_run, len(names), universe.now_ist())
    finally:
        _state.starting = False
    _state.active = run_id
    task = asyncio.create_task(execute(run_id, names, rerun=bool(tickers), fetchers=fetchers or packs.LIVE))
    _state.tasks[run_id] = task
    task.add_done_callback(lambda _: _state.tasks.pop(run_id, None))
    return run_id


async def wait(run_id: int) -> str | None:
    """Wait for a run started in this process; its final status, or None if it is not running here."""
    task = _state.tasks.get(run_id)
    return await task if task is not None else None


async def _rebuild_book(run_id: int, forecast_run: int, rec: Recorder) -> None:
    try:
        trades = await asyncio.to_thread(portfolio_service.rebuild_after_run, forecast_run)
    except Exception:  # the forecasts are saved; a book that cannot be priced now catches up on the next read
        logger.exception("run %s: rebuilding the paper book failed", run_id)
        return
    rec.say(f"Practice portfolio rebuilt: {len(trades)} paper trades planned.")


async def execute(
    run_id: int, tickers: Sequence[str], *, rerun: bool = False, fetchers: packs.Fetchers | None = None
) -> str:
    """Run, commit and announce one run. Always ends with a `done` event and frees the run slot."""
    key = str(run_id)
    bus.forget(key)  # a closed channel left under this id (e.g. a reset database) would swallow every event
    rec = Recorder(run_id, lambda event, data: bus.emit(key, event, data))
    _state.live[run_id] = rec
    status = "failed"
    try:
        await asyncio.to_thread(_set_status, run_id, "running")
        outcome = await orchestrator.run_full(run_id, tickers, rec, fetchers=fetchers or packs.LIVE)
        if outcome.status == "failed":
            await asyncio.to_thread(_fail, run_id, rec, outcome)
        else:
            forecast_run = await asyncio.to_thread(commit_run, run_id, outcome, rec, rerun=rerun)
            status = outcome.status
            await _rebuild_book(run_id, forecast_run, rec)
    except Exception:
        logger.exception("run %s failed", run_id)
        rec.emit("error", {"ticker": None, "code": "run_failed", "detail": "The run could not be saved."})
        rec.say("The run could not be saved: nothing was written to the ledger.")
        await asyncio.to_thread(_fail, run_id, rec, None)
    finally:
        rec.emit("cost", (await asyncio.to_thread(rec.cost)).model_dump(mode="json"))
        rec.emit("done", {"run_id": run_id, "status": status})
        bus.close(key)
        _state.live.pop(run_id, None)
        _state.active = None
    return status


# ---------- reads ----------


def _json(raw: str | None, default: Any) -> Any:
    return json.loads(raw) if raw else default


def _to_run(row: sqlite3.Row, *, detail: bool) -> Run:
    live = _state.live.get(int(row["id"]))
    cost = live.cost() if live else Cost.model_validate(_json(row["cost_json"], {}))
    run = Run(
        id=row["id"],
        kind=row["kind"],
        status=row["status"],
        started_at=row["started_at"],
        committed_at=row["committed_at"],
        resolves_on=row["resolves_on"] or "",
        stocks_done=live.finished if live else row["stocks_done"],
        stocks_total=row["stocks_total"],
        cost=cost,
        model=ModelInfo.model_validate(_json(row["model_json"], {"provider": "", "model": ""})),
        data_sources=_json(row["data_sources_json"], []),
        shock=RunShock.model_validate(_json(row["shock_json"], None)) if row["shock_json"] else None,
    )
    if not detail:
        return run
    stages = live.stages() if live else [Stage.model_validate(s) for s in _json(row["stages_json"], [])]
    log = list(live.log) if live else [LogLine.model_validate(line) for line in _json(row["log_json"], [])]
    return run.model_copy(update={"stages": stages, "log": log})


def latest_run() -> Run:
    """The last `done` or `partial` full run; 404 `no_run_yet` before the first one."""
    with session() as conn:
        row = conn.execute(
            "SELECT * FROM runs WHERE kind = 'full' AND status IN ('done', 'partial') ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        raise _no_run_yet()
    return _to_run(row, detail=False)


def list_runs(limit: int = 10) -> list[Run]:
    """Full and shock runs, newest first (without stages and log)."""
    with session() as conn:
        rows = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (min(max(limit, 1), MAX_LIST),)).fetchall()
    return [_to_run(r, detail=False) for r in rows]


def get_run(run_id: int) -> Run:
    """One run with its stages and log; 404 `unknown_run`."""
    with session() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise _unknown_run(run_id)
    return _to_run(row, detail=True)


def events_key(run_id: int) -> str:
    """The bus key to stream for a run. A finished run this process no longer holds replays a lone `done`."""
    run = get_run(run_id)
    key = str(run_id)
    if run.status in FINISHED and not bus.history(key) and not bus.is_closed(key):
        bus.emit(key, "done", {"run_id": run_id, "status": run.status})
        bus.close(key)
    return key
