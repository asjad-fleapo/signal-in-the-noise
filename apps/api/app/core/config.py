"""Typed settings, read once from the environment (see .env.example).

Everything the API reads from the environment goes through `get_settings()`, so
there is one place to see what can be configured and what the defaults are.
Secrets are never stored here: for API keys we only record whether one is set.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[2]  # apps/api
DEFAULT_DB_PATH = API_ROOT / "var" / "dost.db"
DEFAULT_CORS_ORIGINS = "http://localhost:5173"  # the Vite dev server
DEFAULT_LLM_PROVIDER = "anthropic"
DEFAULT_MODELS = {  # strong tier: Judge and Skeptic (design/dost/logic/pipeline.md §6)
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4o-mini",
}
DEFAULT_CHEAP_MODELS = {  # cheap tier: every other agent
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-4o-mini",
}
DEFAULT_RUN_BUDGET_INR = 400.0  # hard stop for one full run (pipeline.md §7)
DEFAULT_USD_INR = 84.92  # USD -> INR for cost accounting when USD_INR is unset (pipeline.md §7)
TRUE_VALUES = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class LLMConfig:
    """Which LLM the agents call. The key's value never leaves the environment."""

    provider: str
    model: str
    api_key_set: bool
    model_cheap: str = ""


@dataclass(frozen=True)
class Settings:
    """Everything configurable, typed. Build with `Settings.from_env`; read with `get_settings()`."""

    cors_origins: list[str]
    db_path: Path
    llm: LLMConfig
    run_budget_inr: float = DEFAULT_RUN_BUDGET_INR
    usd_inr: float = DEFAULT_USD_INR
    shock_replay: bool = False
    official_mirror_hosts: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        """Build settings from an environment mapping (os.environ in the app, a dict in tests)."""
        return cls(
            cors_origins=parse_cors_origins(env.get("CORS_ORIGINS")),
            db_path=Path(env.get("DB_PATH") or DEFAULT_DB_PATH),
            llm=llm_config_from_env(env),
            run_budget_inr=parse_positive_float(env.get("RUN_BUDGET_INR"), DEFAULT_RUN_BUDGET_INR),
            usd_inr=parse_positive_float(env.get("USD_INR"), DEFAULT_USD_INR),
            shock_replay=(env.get("SHOCK_REPLAY") or "").strip().lower() in TRUE_VALUES,
            official_mirror_hosts=parse_csv(env.get("OFFICIAL_MIRROR_HOSTS")),
        )


def parse_csv(raw: str | None) -> list[str]:
    """Split a comma-separated value, dropping blanks. Unset or empty means no items."""
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


def parse_cors_origins(raw: str | None) -> list[str]:
    """Split a comma-separated CORS_ORIGINS value, dropping blanks. Unset means the Vite dev origin."""
    return parse_csv(DEFAULT_CORS_ORIGINS if raw is None else raw)


def parse_positive_float(raw: str | None, default: float) -> float:
    """A positive number from the environment; unset, malformed or non-positive values give `default`."""
    try:
        value = float(raw) if raw else default
    except ValueError:
        return default
    return value if value > 0 else default


def llm_config_from_env(env: Mapping[str, str]) -> LLMConfig:
    """LLM_PROVIDER (case-insensitive), the two model tiers, and whether <PROVIDER>_API_KEY is set.

    LLM_MODEL is the strong tier and LLM_MODEL_CHEAP the cheap tier; each falls back to the
    provider's default. `app.llm` reads this, so switching provider is an env change (ADR 0004).
    """
    provider = (env.get("LLM_PROVIDER") or DEFAULT_LLM_PROVIDER).lower()
    return LLMConfig(
        provider=provider,
        model=env.get("LLM_MODEL") or DEFAULT_MODELS.get(provider, ""),
        api_key_set=bool(env.get(f"{provider.upper()}_API_KEY")),
        model_cheap=env.get("LLM_MODEL_CHEAP") or DEFAULT_CHEAP_MODELS.get(provider, ""),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Settings from os.environ, read on first use and then cached. Tests call `get_settings.cache_clear()`."""
    return Settings.from_env(os.environ)
