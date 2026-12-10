"""Market Shock routes (api-contract §13 to §15): submit an item, follow its check live, read the result."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, Path, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.services import shock as service
from app.services import spend_guard
from app.services.shock import ShockBusyError, ShockInput
from app.shock.models import ShockView, Submitted

router = APIRouter(prefix="/api/shock", tags=["shock"])

ShockId = Path(pattern=r"^shk_[a-z0-9_]{1,40}$", description="A shock id, e.g. shk_0003")
# Form fields are capped generously here; the service applies the exact contract limits with plain messages.
TEXT_CAP = 8_000


class Busy(BaseModel):
    """409 `shock_in_progress`: the contract error body plus the running shock's id."""

    detail: str
    code: str
    shock_id: str


@router.post(
    "",
    response_model=Submitted,
    status_code=202,
    responses={
        200: {"model": Submitted},
        409: {"model": Busy},
        429: {"description": "shock_rate_limited or daily_spend_cap (with Retry-After)"},
    },
)
async def submit(
    request: Request,
    text: Annotated[str | None, Form(max_length=TEXT_CAP)] = None,
    url: Annotated[str | None, Form(max_length=TEXT_CAP)] = None,
    claimed_source: Annotated[str | None, Form(max_length=TEXT_CAP)] = None,
    preset: Annotated[str | None, Form(max_length=40)] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> JSONResponse:
    """Start checking one item (text, link, PDF or a preset). 202 with the new id; 200 when already counted.

    Live checks are rate-limited per client IP and per day; "already counted" and replays are free.
    """
    form = ShockInput(text=text, url=url, claimed_source=claimed_source, preset=preset, file=file)
    ip = spend_guard.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    try:
        body, status = await service.submit(form, client_ip=ip)
    except ShockBusyError as exc:
        busy = Busy(detail=exc.detail, code=exc.code, shock_id=exc.shock_id)
        return JSONResponse(status_code=exc.status, content=busy.model_dump())
    return JSONResponse(status_code=status, content=body.model_dump())


@router.get("/{shock_id}/events")
async def events(shock_id: str = ShockId) -> StreamingResponse:
    """The live step list as server-sent events; a late client gets every event so far first."""
    return StreamingResponse(
        service.event_frames(shock_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{shock_id}", response_model=ShockView)
def result(shock_id: str = ShockId) -> ShockView:
    """The result; while the check runs, `status: "running"` with the item so far."""
    return service.get_result(shock_id)
