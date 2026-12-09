"""Runs: start a full run, follow it live, read it back (design/dost/api-contract.md §3–5).

POST /api/runs → 202 {run_id} (409 `run_in_progress` while one is going; `tickers` re-runs only those),
GET /api/runs/latest, GET /api/runs?limit=, GET /api/runs/{id} (with stages and log), and
GET /api/runs/{id}/events (SSE). The work is in `app.services.runs`.
"""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.sse import sse_stream
from app.data import universe
from app.domain.models import Run
from app.services import runs as service

router = APIRouter(prefix="/api/runs", tags=["runs"])


class RunIn(BaseModel):
    """Start a run: all 40 stocks, or only `tickers` (for "Retry ITC")."""

    model_config = ConfigDict(extra="forbid")

    tickers: list[str] | None = Field(default=None, min_length=1, max_length=universe.UNIVERSE_SIZE)

    @field_validator("tickers")
    @classmethod
    def in_universe(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        unknown = [t for t in value if t not in universe.TICKERS]
        if unknown:
            raise ValueError(f"not one of the 40 stocks we follow: {', '.join(unknown[:5])}")
        if len(set(value)) != len(value):
            raise ValueError("each ticker may appear only once")
        return value


class RunStarted(BaseModel):
    """202 body: the id to follow."""

    run_id: int


class RunList(BaseModel):
    """GET /api/runs body."""

    runs: list[Run]


@router.post("", status_code=202, response_model=RunStarted, responses={409: {"description": "run_in_progress"}})
async def start(body: RunIn | None = None) -> RunStarted:
    """Start a run in the background; follow it at /api/runs/{run_id}/events."""
    return RunStarted(run_id=await service.start_run(body.tickers if body else None))


@router.get("/latest", response_model=Run, responses={404: {"description": "no_run_yet"}})
def latest() -> Run:
    """The last finished (done or partial) full run."""
    return service.latest_run()


@router.get("", response_model=RunList)
def runs(limit: int = Query(default=10, ge=1, le=service.MAX_LIST)) -> RunList:
    """Full and shock runs, newest first."""
    return RunList(runs=service.list_runs(limit))


@router.get("/{run_id}", response_model=Run, responses={404: {"description": "unknown_run"}})
def run(run_id: int) -> Run:
    """One run with its stage timeline and log."""
    return service.get_run(run_id)


@router.get("/{run_id}/events", responses={404: {"description": "unknown_run"}})
def events(run_id: int) -> StreamingResponse:
    """Server-sent progress events; a late subscriber gets the whole history first."""
    return sse_stream(service.events_key(run_id))
