"""GET /health: liveness for Render's health check, plus which LLM is configured (never the key)."""

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    """Liveness plus which LLM is configured (never the key itself)."""
    llm = get_settings().llm
    return {
        "status": "ok",
        "paper_only": True,
        "llm": {"provider": llm.provider, "model": llm.model, "api_key_set": llm.api_key_set},
    }
