"""GET /api/ledger and GET /api/ledger/summary: the append-only forecast ledger (api-contract §9).

There is deliberately no route that updates or deletes a forecast.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.domain.models import LedgerSummary
from app.services.ledger import LedgerPage, get_summary, list_ledger
from app.store.ledger import MAX_LIMIT, RunRef

router = APIRouter(prefix="/api/ledger", tags=["ledger"])

RunParam = Annotated[str, Query(pattern=r"^(latest|[0-9]{1,9})$", description='"latest" or a run id')]


def _run_ref(run: str) -> RunRef:
    return "latest" if run == "latest" else int(run)


@router.get("", response_model=LedgerPage)
def ledger_page(
    run: RunParam = "latest",
    ticker: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9&-]{1,20}$")] = None,
    status: Literal["open", "resolved_yes", "resolved_no"] | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 40,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> LedgerPage:
    """Every version of every forecast in the run, oldest first; only the last version is not superseded."""
    return list_ledger(run=_run_ref(run), ticker=ticker, status=status, limit=limit, offset=offset)


@router.get("/summary", response_model=LedgerSummary)
def ledger_summary(run: RunParam = "latest") -> LedgerSummary:
    """The report-card tiles; 404 `no_run_yet` before the first run."""
    return get_summary(_run_ref(run))
