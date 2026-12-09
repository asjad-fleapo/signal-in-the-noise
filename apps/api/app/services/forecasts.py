"""GET /api/forecasts: the run and the current version of each of its forecasts, ranked by chance.

Forecasts come from the append-only ledger (`app.store.ledger.current_forecasts`), the run from the
`runs` table. Without live quotes a forecast shows its base close and a 0% change (ledger default).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from pydantic import BaseModel

from app.core.errors import ApiError
from app.data import universe
from app.domain.models import Cost, Forecast, ModelInfo, Run, RunShock
from app.store import ledger
from app.store.db import session

Sort = Literal["p_desc", "p_asc"]
_ORDER = {t: i for i, t in enumerate(universe.TICKERS)}


class ForecastsResponse(BaseModel):
    """`{ run: Run; forecasts: Forecast[] }` (api-contract endpoint 6; `ForecastsResponse` in types.ts)."""

    run: Run
    forecasts: list[Forecast]


def _json(raw: str | None, default: Any) -> Any:
    return json.loads(raw) if raw else default


def load_run(conn: sqlite3.Connection, run_id: int) -> Run | None:
    """The run row as a contract `Run` (no stages or log: those belong to GET /api/runs/{id})."""
    cur = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
    names = [c[0] for c in cur.description]
    values = cur.fetchone()
    if values is None:
        return None
    row = dict(zip(names, tuple(values), strict=True))
    resolves_on = (
        row["resolves_on"]
        or conn.execute(
            "SELECT MIN(resolves_on) FROM forecast_versions WHERE run_id = ? AND version = 1", (run_id,)
        ).fetchone()[0]
    )
    shock = _json(row["shock_json"], None)
    return Run(
        id=row["id"],
        kind=row["kind"],
        status=row["status"],
        started_at=row["started_at"],
        committed_at=row["committed_at"],
        resolves_on=resolves_on or "",
        stocks_done=row["stocks_done"],
        stocks_total=row["stocks_total"],
        cost=Cost.model_validate(_json(row["cost_json"], {})),
        model=ModelInfo.model_validate(_json(row["model_json"], {"provider": "unknown", "model": "unknown"})),
        data_sources=_json(row["data_sources_json"], []),
        shock=RunShock.model_validate(shock) if shock else None,
    )


def ranked(forecasts: list[Forecast], sort: Sort) -> list[Forecast]:
    """By `p_yes` (descending for `p_desc`), ties in universe order so the list is stable."""
    sign = -1 if sort == "p_desc" else 1
    return sorted(forecasts, key=lambda f: (sign * f.p_yes, _ORDER.get(f.ticker, len(_ORDER))))


def list_forecasts(run: ledger.RunRef = "latest", sort: Sort = "p_desc") -> ForecastsResponse:
    """The run and its forecasts (latest version each). 404 `no_run_yet` before the first run or for an unknown run."""
    with session() as conn:
        run_id = ledger.latest_run_id(conn) if run == "latest" else run
        forecasts = ledger.current_forecasts(conn, run_id) if run_id is not None else []
        run_model = load_run(conn, run_id) if run_id is not None else None
    if run_model is None or not forecasts:
        detail = f"Run {run} has no forecasts." if run != "latest" else "The first research run has not finished yet."
        raise ApiError(404, "no_run_yet", detail)
    return ForecastsResponse(run=run_model, forecasts=ranked(forecasts, sort))
