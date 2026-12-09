"""app/api/health.py: GET /health for Render's health check."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.core.config import DEFAULT_MODELS


def test_health_reports_configured_llm_without_the_key(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="anthropic", LLM_MODEL=None, ANTHROPIC_API_KEY="test-key")
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "paper_only": True,
        "llm": {"provider": "anthropic", "model": DEFAULT_MODELS["anthropic"], "api_key_set": True},
    }
    assert "test-key" not in res.text  # the key itself never leaves the server


def test_health_without_a_key(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="openai", LLM_MODEL="gpt-test", OPENAI_API_KEY=None)
    llm = client.get("/health").json()["llm"]
    assert llm == {"provider": "openai", "model": "gpt-test", "api_key_set": False}


def test_health_needs_no_network_or_market_data(client: TestClient) -> None:
    """Render polls /health: it must answer even when every data source is down (yfinance is blocked here)."""
    assert client.get("/health").status_code == 200
