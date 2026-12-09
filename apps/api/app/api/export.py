"""GET /api/export/forecasts.csv, /api/export/portfolio.csv and /api/export/readme (api-contract §11).

The CSVs download as attachments; the README block is markdown for the report card's copy buttons.
"""

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse, StreamingResponse

from app.services.export import forecasts_csv, portfolio_csv, readme_block
from app.store.ledger import RunRef

router = APIRouter(prefix="/api/export", tags=["export"])

CSV_TYPE = "text/csv; charset=utf-8"


def _attachment(name: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}


def _run_ref(run: str) -> RunRef | None:
    if run == "all":
        return None
    return "latest" if run == "latest" else int(run)


@router.get("/forecasts.csv", response_class=StreamingResponse)
def export_forecasts(
    run: Annotated[str, Query(pattern=r"^(latest|all|[0-9]{1,9})$")] = "latest",
) -> StreamingResponse:
    """One row per forecast version, sorted by forecast id then version."""
    return StreamingResponse(forecasts_csv(_run_ref(run)), media_type=CSV_TYPE, headers=_attachment("forecasts.csv"))


@router.get("/portfolio.csv", response_class=StreamingResponse)
def export_portfolio() -> StreamingResponse:
    """One row per date and paper holding, plus a CASH row per date."""
    return StreamingResponse(portfolio_csv(), media_type=CSV_TYPE, headers=_attachment("portfolio.csv"))


@router.get("/readme", response_class=PlainTextResponse)
def export_readme() -> PlainTextResponse:
    """The README outputs block, generated from the database and backtest.json."""
    return PlainTextResponse(readme_block(), media_type="text/markdown; charset=utf-8")
