"""LLM provider selection, configured by environment variables."""

import os
from dataclasses import dataclass

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4o-mini",
}


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key_set: bool


def get_llm_config() -> LLMConfig:
    """Read LLM_PROVIDER / LLM_MODEL and the matching API key from the environment.

    No provider SDK is wired in yet; agents will call through this config so the
    provider can be swapped without code changes.
    """
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    model = os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(provider, "")
    key_var = f"{provider.upper()}_API_KEY"
    return LLMConfig(provider=provider, model=model, api_key_set=bool(os.getenv(key_var)))
