"""GET /api/sources/{source_id} → the cited pages of a stored document, with back-links to the claims."""

from typing import Annotated

from fastapi import APIRouter, Path

from app.services.sources import SourceView, get_source_view

router = APIRouter(prefix="/api", tags=["sources"])


@router.get("/sources/{source_id}", response_model=SourceView)
def source(
    source_id: Annotated[str, Path(max_length=170, description="source id, e.g. src_hdfcbank_q2fy27")],
) -> SourceView:
    """Cited pages (±1), blocks with quote offsets and labels, `used_in` and `support`; 404 `unknown_source`."""
    return get_source_view(source_id)
