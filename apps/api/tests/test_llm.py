"""llm.py: provider/model/key selection from the environment."""

from __future__ import annotations

import pytest

from llm import DEFAULT_MODELS, get_llm_config


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("LLM_PROVIDER", "LLM_MODEL", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)


def test_defaults_to_anthropic_without_key() -> None:
    cfg = get_llm_config()
    assert cfg.provider == "anthropic"
    assert cfg.model == DEFAULT_MODELS["anthropic"]
    assert cfg.api_key_set is False


def test_provider_is_case_insensitive_and_reads_matching_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "OpenAI")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    cfg = get_llm_config()
    assert cfg.provider == "openai"
    assert cfg.model == DEFAULT_MODELS["openai"]
    assert cfg.api_key_set is True


def test_explicit_model_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "custom-model")
    assert get_llm_config().model == "custom-model"


def test_unknown_provider_has_no_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mystery")
    assert get_llm_config().model == ""
