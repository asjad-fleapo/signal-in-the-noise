"""GET /api/research/{ticker} → Research: claims, debate, verdict and receipts for one stock."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.domain.models import Research
from app.services.research import get_research

router = APIRouter(prefix="/api", tags=["research"])


@router.get("/research/{ticker}", response_model=Research)
def research(
    ticker: Annotated[str, Path(max_length=20, description="NSE ticker from the 40-stock universe")],
    version: Annotated[int | None, Query(ge=1, le=9999, description="forecast version; latest when omitted")] = None,
) -> Research:
    """The research document; 404 `unknown_ticker` outside the universe, `no_run_yet` before any research."""
    return get_research(ticker, version)
