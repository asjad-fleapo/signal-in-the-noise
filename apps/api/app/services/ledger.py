"""The append-only ledger as the report card reads it: every version of every forecast, and the summary tiles.

Spec: design/dost/logic/forecast-and-calibration.md §3 and api-contract.md endpoint 9.
Reads only: there is no update or delete path for forecasts anywhere in the API.
Repository errors (bad filters) become 422 `bad_request`; a summary before the first run is 404 `no_run_yet`.
"""

from __future__ import annotations

from pydantic import BaseModel

from app.core.errors import ApiError
from app.domain.models import LedgerRow, LedgerSummary
from app.store import ledger
from app.store.db import session
from app.store.ledger import LedgerError, RunRef


class LedgerPage(BaseModel):
    """`GET /api/ledger` → `{ rows: LedgerRow[]; total: number }` (rows oldest version first)."""

    rows: list[LedgerRow]
    total: int


def list_ledger(
    *, run: RunRef = "latest", ticker: str | None = None, status: str | None = None, limit: int = 40, offset: int = 0
) -> LedgerPage:
    """One row per forecast of `run`, sorted by forecast id, filtered and paged. Empty before the first run."""
    try:
        with session() as conn:
            rows, total = ledger.ledger_rows(conn, run=run, ticker=ticker, status=status, limit=limit, offset=offset)
    except LedgerError as exc:
        raise ApiError(422, "bad_request", str(exc)) from exc
    return LedgerPage(rows=rows, total=total)


def get_summary(run: RunRef = "latest") -> LedgerSummary:
    """Open / resolved counts, average chance, next resolution date, live Brier (null until resolved), revised."""
    with session() as conn:
        result = ledger.summary(conn, run)
    if result is None:
        raise ApiError(404, "no_run_yet", "No forecasts have been saved yet. Start a run from Home.")
    return result
