"""GET /health: liveness for Render's health check, which LLM is configured (never the key) and data sources."""

from dataclasses import asdict

from fastapi import APIRouter

from app.core.config import get_settings
from app.data import source_status

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    """Liveness, paper-only, both model tiers (never the key itself) and each data source's status."""
    llm = get_settings().llm
    return {
        "status": "ok",
        "paper_only": True,
        "llm": {
            "provider": llm.provider,
            "model": llm.model,
            "model_cheap": llm.model_cheap,
            "api_key_set": llm.api_key_set,
        },
        "data_sources": [asdict(s) for s in source_status.snapshot()],
    }
