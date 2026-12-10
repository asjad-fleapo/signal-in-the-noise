"""app/core/config.py: typed settings from the environment (CORS, DB path, LLM provider)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from app.core.config import (
    DEFAULT_CHEAP_MODELS,
    DEFAULT_CORS_ORIGINS,
    DEFAULT_DB_PATH,
    DEFAULT_MODELS,
    DEFAULT_RUN_BUDGET_INR,
    DEFAULT_USD_INR,
    Settings,
    get_settings,
    llm_config_from_env,
    parse_cors_origins,
    parse_csv,
    parse_non_negative_float,
    parse_positive_float,
    spend_guard_from_env,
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
    assert s.llm.provider == "mesh"
    assert s.llm.model == DEFAULT_MODELS["mesh"]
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


def test_new_settings_have_safe_defaults() -> None:
    s = Settings.from_env({})
    assert s.run_budget_inr == DEFAULT_RUN_BUDGET_INR == 100
    assert s.usd_inr == DEFAULT_USD_INR == 84.92
    assert s.shock_replay is False
    assert s.official_mirror_hosts == []
    assert s.llm.model_cheap == DEFAULT_CHEAP_MODELS["mesh"]


def test_new_settings_read_from_env() -> None:
    s = Settings.from_env(
        {
            "RUN_BUDGET_INR": "250",
            "USD_INR": "85.5",
            "SHOCK_REPLAY": "True",
            "OFFICIAL_MIRROR_HOSTS": "a.example, b.example,",
            "LLM_MODEL_CHEAP": "cheap-model",
        }
    )
    assert (s.run_budget_inr, s.usd_inr, s.shock_replay) == (250, 85.5, True)
    assert s.official_mirror_hosts == ["a.example", "b.example"]
    assert s.llm.model_cheap == "cheap-model"


@pytest.mark.parametrize(
    ("raw", "expected"), [(None, 7.0), ("", 7.0), ("abc", 7.0), ("-3", 7.0), ("0", 7.0), ("2.5", 2.5)]
)
def test_parse_positive_float_falls_back_on_bad_values(raw: str | None, expected: float) -> None:
    assert parse_positive_float(raw, 7.0) == expected


@pytest.mark.parametrize(("raw", "expected"), [(None, []), ("", []), (" x ,, y", ["x", "y"])])
def test_parse_csv(raw: str | None, expected: list[str]) -> None:
    assert parse_csv(raw) == expected


@pytest.mark.parametrize("value", ["0", "false", "no", "", "maybe"])
def test_shock_replay_is_off_unless_truthy(value: str) -> None:
    assert Settings.from_env({"SHOCK_REPLAY": value}).shock_replay is False


def test_cheap_model_defaults_per_provider() -> None:
    assert llm_config_from_env({"LLM_PROVIDER": "openai"}).model_cheap == DEFAULT_CHEAP_MODELS["openai"]
    assert llm_config_from_env({"LLM_PROVIDER": "mystery"}).model_cheap == ""


def test_spend_guard_defaults_are_safe() -> None:
    guard = Settings.from_env({}).guard
    assert guard.run_trigger_token == ""  # no token: runs are locked
    assert (guard.run_cooldown_min, guard.daily_spend_cap_inr) == (30.0, 150.0)
    assert (guard.shock_live_per_ip_per_hour, guard.shock_live_per_day) == (5, 20)


def test_spend_guard_reads_env_and_hides_the_token() -> None:
    guard = spend_guard_from_env(
        {
            "RUN_TRIGGER_TOKEN": " owner-key ",
            "RUN_COOLDOWN_MIN": "0",
            "DAILY_SPEND_CAP_INR": "80",
            "SHOCK_LIVE_PER_IP_PER_HOUR": "2",
            "SHOCK_LIVE_PER_DAY": "9",
        }
    )
    assert (guard.run_trigger_token, guard.run_cooldown_min, guard.daily_spend_cap_inr) == ("owner-key", 0.0, 80.0)
    assert (guard.shock_live_per_ip_per_hour, guard.shock_live_per_day) == (2, 9)
    assert "owner-key" not in repr(guard)
    assert "run_trigger_token=set" in repr(guard)


@pytest.mark.parametrize("raw", ["-5", "abc", "0", "1.5"])
def test_bad_limits_fall_back_to_defaults(raw: str) -> None:
    guard = spend_guard_from_env({"SHOCK_LIVE_PER_DAY": raw, "DAILY_SPEND_CAP_INR": raw if raw != "1.5" else "-1"})
    assert guard.shock_live_per_day == 20
    assert guard.daily_spend_cap_inr == 150.0


@pytest.mark.parametrize(("raw", "expected"), [(None, 30.0), ("", 30.0), ("x", 30.0), ("-1", 30.0), ("0", 0.0)])
def test_parse_non_negative_float(raw: str | None, expected: float) -> None:
    assert parse_non_negative_float(raw, 30.0) == expected
