"""GET /api/explain/{ticker}?lang=en|hi → Explain: the plain-language card (api-contract.md §20)."""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from app.domain.models import Explain, Lang
from app.services.explain import get_explain

router = APIRouter(prefix="/api", tags=["explain"])

PENDING: dict[int | str, dict[str, Any]] = {
    202: {"description": 'Hindi is still being written: `{"code": "explain_pending"}`'},
    404: {"description": "`unknown_ticker` outside the universe, `no_run_yet` before the research is done"},
}


@router.get("/explain/{ticker}", response_model=Explain, responses=PENDING)
async def explain(
    ticker: Annotated[str, Path(max_length=20, description="NSE ticker from the 40-stock universe")],
    lang: Annotated[Lang, Query(description="card language")] = "en",
) -> Explain:
    """The card for the stock's current forecast version, in English or Hindi."""
    return await get_explain(ticker, lang)
