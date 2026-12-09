"""`run_shock`: the Market Shock step machine (market-shock.md §2 to §4, api-contract §14).

Received, scan and verify run in that fixed order; a verified item goes on to `rethink` (research →
risk). When a step stops the flow, fails or the 60 s deadline passes, every later step is sent once
with `skip`, then `cost` and `done` with the `ShockResult`. The event list is saved to
`shocks.events_json`, so a late client and `GET /api/shock/{id}` can rebuild the result.

The logic docs put `run_shock` in `app/agents/orchestrator.py`; it lives here so the shock work never
collides with the full-run orchestrator.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Literal

from app import llm
from app.core.errors import ApiError
from app.domain.models import ShockStep
from app.shock import rethink, steps, store
from app.shock.models import (
    SAMPLE_NOTE,
    STEPS,
    TITLES,
    ErrorEvent,
    ShockView,
    Status,
    StepEvent,
    step_event,
)
from app.shock.steps import ShockContext, Stop
from app.store.db import session

logger = logging.getLogger(__name__)

DEADLINE_S = 60.0  # market-shock.md §3: the run finishes by now with whatever is complete
TIMED_OUT = "Ran out of time, so nothing changed."
FAILED = "Something went wrong while checking. Nothing changed."
FIRST_STEPS: tuple[tuple[ShockStep, steps.StepFn], ...] = (
    ("received", steps.received),
    ("scan", steps.scan),
    ("verify", steps.verify),
)


def _close_active(ctx: ShockContext, state: Literal["warn", "fail"], detail: str) -> None:
    """End the step that was running when the run was cut short, so the list never hangs on `active`."""
    if ctx.active is None or ctx.active in ctx.finished:
        return
    ctx.emit("step", StepEvent(step=ctx.active, state=state, title=TITLES[ctx.active], detail=detail))
    if ctx.stop is None:
        ctx.stop = Stop("held", ctx.active)


def _skip_rest(ctx: ShockContext) -> None:
    for step in STEPS:
        if step not in ctx.finished:
            ctx.emit("step", step_event(step, "skip"))


async def _steps(ctx: ShockContext) -> rethink.Rethought | None:
    for step, fn in FIRST_STEPS:
        await steps.run_step(ctx, step, fn)
        if ctx.stop is not None:
            return None
    return await rethink.rethink(ctx)


def _result(ctx: ShockContext, status: Status, done: rethink.Rethought | None, seconds: float) -> ShockView:
    stop = ctx.stop or Stop(done.outcome if done else "held", None)
    diffs = done.diffs if done else []
    changed = {d.ticker for d in diffs}
    with session() as conn:
        unchanged = store.unchanged(conn, [t for t in ctx.item.tickers if t not in changed])
    cost = llm.cost_for(ctx.run_id).model_copy(update={"seconds": round(seconds, 1)})
    return ShockView(
        id=ctx.shock_id,
        status=status,
        outcome=stop.outcome,
        stopped_at=stop.stopped_at,
        item=ctx.item,
        diffs=diffs,
        unchanged=unchanged,
        new_receipts=done.new_receipts if done else [],
        judge_text=done.judge_text if done else ctx.judge_text,
        portfolio=done.portfolio if done else None,
        ledger_rows_written=done.ledger_rows_written if done else 0,
        cost=cost,
        polite_reply=ctx.polite_reply if stop.outcome == "rejected" else None,
        sample_note=SAMPLE_NOTE if ctx.sample else None,
    )


async def run_shock(ctx: ShockContext, deadline_s: float | None = None) -> ShockView:
    """Run one shock to its end and return the result; the stream gets `done` and closes whatever happens."""
    started = time.monotonic()
    status: Status = "done"
    done: rethink.Rethought | None = None
    try:
        async with asyncio.timeout(deadline_s or DEADLINE_S):
            done = await _steps(ctx)
    except TimeoutError:
        _close_active(ctx, "warn", TIMED_OUT)
    except Exception as exc:  # any failure ends the shock as failed with nothing changed (§8, provider error)
        logger.exception("shock %s failed", ctx.shock_id)
        status = "failed"
        code, detail = (exc.code, exc.detail) if isinstance(exc, ApiError) else ("shock_failed", FAILED)
        ctx.emit("error", ErrorEvent(code=code, detail=detail))
        _close_active(ctx, "fail", detail)
    _skip_rest(ctx)
    result = _result(ctx, status, done, time.monotonic() - started)
    ctx.emit("cost", result.cost)
    ctx.emit("done", result)
    try:
        with session() as conn:
            store.finish(
                conn,
                ctx.run_id,
                result,
                ctx.events.history(ctx.shock_id),
                stocks_rethought=done.stocks_rethought if done else 0,
            )
    finally:
        ctx.events.close(ctx.shock_id)
    return result
