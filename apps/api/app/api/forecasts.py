"""GET /api/forecasts → {run, forecasts}: the current version of every forecast in a run, ranked."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.services.forecasts import ForecastsResponse, Sort, list_forecasts

router = APIRouter(prefix="/api", tags=["forecasts"])


@router.get("/forecasts", response_model=ForecastsResponse)
def forecasts(
    run: Annotated[str, Query(pattern=r"^(latest|[1-9][0-9]{0,8})$", description="`latest` or a run id")] = "latest",
    sort: Sort = "p_desc",
) -> ForecastsResponse:
    """The run and one row per stock (latest version, `prev` when revised); 404 `no_run_yet` before the first run."""
    return list_forecasts("latest" if run == "latest" else int(run), sort)
