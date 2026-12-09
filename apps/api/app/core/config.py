"""Typed settings, read once from the environment (see .env.example).

Everything the API reads from the environment goes through `get_settings()`, so
there is one place to see what can be configured and what the defaults are.
Secrets are never stored here: for API keys we only record whether one is set.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[2]  # apps/api
DEFAULT_DB_PATH = API_ROOT / "var" / "dost.db"
DEFAULT_CORS_ORIGINS = "http://localhost:5173"  # the Vite dev server
DEFAULT_LLM_PROVIDER = "anthropic"
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4o-mini",
}


@dataclass(frozen=True)
class LLMConfig:
    """Which LLM the agents call. The key's value never leaves the environment."""

    provider: str
    model: str
    api_key_set: bool


@dataclass(frozen=True)
class Settings:
    cors_origins: list[str]
    db_path: Path
    llm: LLMConfig

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        """Build settings from an environment mapping (os.environ in the app, a dict in tests)."""
        return cls(
            cors_origins=parse_cors_origins(env.get("CORS_ORIGINS")),
            db_path=Path(env.get("DB_PATH") or DEFAULT_DB_PATH),
            llm=llm_config_from_env(env),
        )


def parse_cors_origins(raw: str | None) -> list[str]:
    """Split a comma-separated CORS_ORIGINS value, dropping blanks. Unset means the Vite dev origin."""
    value = DEFAULT_CORS_ORIGINS if raw is None else raw
    return [o.strip() for o in value.split(",") if o.strip()]


def llm_config_from_env(env: Mapping[str, str]) -> LLMConfig:
    """LLM_PROVIDER (case-insensitive), LLM_MODEL or the provider's default, and whether <PROVIDER>_API_KEY is set.

    No provider SDK is wired in yet; agents will call through this config so the
    provider can be swapped without code changes.
    """
    provider = env.get("LLM_PROVIDER", DEFAULT_LLM_PROVIDER).lower()
    model = env.get("LLM_MODEL") or DEFAULT_MODELS.get(provider, "")
    return LLMConfig(provider=provider, model=model, api_key_set=bool(env.get(f"{provider.upper()}_API_KEY")))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Settings from os.environ, read on first use and then cached. Tests call `get_settings.cache_clear()`."""
    return Settings.from_env(os.environ)
