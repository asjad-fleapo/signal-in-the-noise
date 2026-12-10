"""app/api/health.py: GET /health for Render's health check."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.core.config import DEFAULT_CHEAP_MODELS, DEFAULT_MODELS
from app.data import source_status


def test_health_reports_configured_llm_without_the_key(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="anthropic", LLM_MODEL=None, LLM_MODEL_CHEAP=None, ANTHROPIC_API_KEY="test-key")
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "paper_only": True,
        "llm": {
            "provider": "anthropic",
            "model": DEFAULT_MODELS["anthropic"],
            "model_cheap": DEFAULT_CHEAP_MODELS["anthropic"],
            "api_key_set": True,
        },
        "data_sources": [],
    }
    assert "test-key" not in res.text  # the key itself never leaves the server


def test_health_without_a_key(client: TestClient, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="openai", LLM_MODEL="gpt-test", LLM_MODEL_CHEAP="gpt-test-small", OPENAI_API_KEY=None)
    llm = client.get("/health").json()["llm"]
    assert llm == {"provider": "openai", "model": "gpt-test", "model_cheap": "gpt-test-small", "api_key_set": False}


def test_health_declares_both_mesh_tiers_by_default(client: TestClient, set_env: Callable[..., None]) -> None:
    """Behind the scenes (spec 19) names both models in use, read from here, never from the web app."""
    set_env(LLM_PROVIDER="mesh", LLM_MODEL=None, LLM_MODEL_CHEAP=None, MESH_API_KEY="k")
    llm = client.get("/health").json()["llm"]
    assert (llm["model"], llm["model_cheap"]) == ("openai/gpt-4.1-mini", "openai/gpt-4.1-nano")


def test_health_needs_no_network_or_market_data(client: TestClient) -> None:
    """Render polls /health: it must answer even when every data source is down (yfinance is blocked here)."""
    assert client.get("/health").status_code == 200


def test_health_lists_data_sources_in_contract_shape(client: TestClient) -> None:
    source_status.record("prices", "NSE prices (delayed, yfinance)", "ok")
    source_status.record("filings", "Exchange filings", "down", note="NSE site did not answer")
    sources = client.get("/health").json()["data_sources"]
    assert [s["key"] for s in sources] == ["filings", "prices"]
    filings, prices = sources
    assert filings == {
        "key": "filings",
        "label": "Exchange filings",
        "last_fetched_at": None,
        "status": "down",
        "note": "NSE site did not answer",
    }
    assert prices["status"] == "ok"
    assert prices["last_fetched_at"] is not None
    assert set(prices) == {"key", "label", "last_fetched_at", "status", "note"}
