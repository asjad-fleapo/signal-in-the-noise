"""app/core/config.py: typed settings from the environment (CORS, DB path, LLM provider)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from app.core.config import (
    DEFAULT_CORS_ORIGINS,
    DEFAULT_DB_PATH,
    DEFAULT_MODELS,
    Settings,
    get_settings,
    llm_config_from_env,
    parse_cors_origins,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, [DEFAULT_CORS_ORIGINS]),
        ("", []),
        ("https://a.example", ["https://a.example"]),
        (" https://a.example , ,http://b.example ", ["https://a.example", "http://b.example"]),
    ],
)
def test_parse_cors_origins(raw: str | None, expected: list[str]) -> None:
    assert parse_cors_origins(raw) == expected


def test_settings_defaults_from_empty_env() -> None:
    s = Settings.from_env({})
    assert s.cors_origins == [DEFAULT_CORS_ORIGINS]
    assert s.db_path == DEFAULT_DB_PATH
    assert s.llm.provider == "anthropic"
    assert s.llm.model == DEFAULT_MODELS["anthropic"]
    assert s.llm.api_key_set is False


def test_default_db_lives_under_apps_api_var() -> None:
    assert DEFAULT_DB_PATH.parent.name == "var"
    assert (DEFAULT_DB_PATH.parents[1] / "app" / "main.py").is_file()


def test_settings_read_every_variable(tmp_path: Path) -> None:
    s = Settings.from_env(
        {
            "CORS_ORIGINS": "https://dost.example",
            "DB_PATH": str(tmp_path / "x.db"),
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "gpt-test",
            "OPENAI_API_KEY": "sk-test",
        }
    )
    assert s.cors_origins == ["https://dost.example"]
    assert s.db_path == tmp_path / "x.db"
    assert (s.llm.provider, s.llm.model, s.llm.api_key_set) == ("openai", "gpt-test", True)


def test_blank_db_path_falls_back_to_default() -> None:
    assert Settings.from_env({"DB_PATH": ""}).db_path == DEFAULT_DB_PATH


def test_provider_is_case_insensitive_and_reads_matching_key() -> None:
    cfg = llm_config_from_env({"LLM_PROVIDER": "OpenAI", "OPENAI_API_KEY": "x"})
    assert cfg.provider == "openai"
    assert cfg.model == DEFAULT_MODELS["openai"]
    assert cfg.api_key_set is True


def test_key_for_another_provider_does_not_count() -> None:
    assert llm_config_from_env({"LLM_PROVIDER": "anthropic", "OPENAI_API_KEY": "x"}).api_key_set is False


def test_empty_key_counts_as_unset() -> None:
    assert llm_config_from_env({"ANTHROPIC_API_KEY": ""}).api_key_set is False


def test_explicit_model_wins() -> None:
    assert llm_config_from_env({"LLM_MODEL": "custom-model"}).model == "custom-model"


def test_unknown_provider_has_no_default_model() -> None:
    assert llm_config_from_env({"LLM_PROVIDER": "mystery"}).model == ""


def test_get_settings_reads_os_environ_once(set_env: Callable[..., None], monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(LLM_MODEL="first")
    assert get_settings().llm.model == "first"
    monkeypatch.setenv("LLM_MODEL", "second")
    assert get_settings() is get_settings()
    assert get_settings().llm.model == "first"  # cached until cleared
    get_settings.cache_clear()
    assert get_settings().llm.model == "second"
