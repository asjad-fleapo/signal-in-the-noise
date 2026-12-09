"""app/llm/providers.py: each SDK response maps to the common result; the provider follows LLM_PROVIDER.

The SDK clients here are fakes injected into the providers; the real clients are blocked by conftest.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2
import openai
import pytest
from pydantic import BaseModel

from app.llm.errors import LLMTimeout, LLMUnavailable
from app.llm.providers import (
    AnthropicProvider,
    Message,
    OpenAIProvider,
    ProviderRequest,
    Usage,
    get_provider,
    set_provider,
)
from tests.fakes import FakeProvider

ProviderClass = type[AnthropicProvider] | type[OpenAIProvider]


class Verdict(BaseModel):
    p_yes: int
    text: str


def _request(system: str = "SYSTEM", user: str = "user turn", effort: Any = "low") -> ProviderRequest:
    return ProviderRequest("judge", "model-x", system, (Message("user", user),), Verdict, 500, effort)


class _Recorder:
    """Stands in for `client.messages.create` / `client.chat.completions.create`."""

    def __init__(self, response: object = None, error: Exception | None = None) -> None:
        self.response, self.error = response, error
        self.kwargs: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> object:
        self.kwargs.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


def _anthropic_message(stop_reason: str = "end_turn", text: str = '{"p_yes": 62, "text": "ok"}') -> object:
    return anthropic.types.Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "model-x",
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {
                "input_tokens": 100,
                "output_tokens": 40,
                "cache_read_input_tokens": 900,
                "cache_creation_input_tokens": 20,
            },
        }
    )


def _anthropic(recorder: _Recorder) -> AnthropicProvider:
    client = SimpleNamespace(messages=SimpleNamespace(create=recorder))
    return AnthropicProvider(cast(anthropic.AsyncAnthropic, client))


def _openai_completion(finish_reason: str = "stop", refusal: str | None = None) -> object:
    return openai.types.chat.ChatCompletion.model_validate(
        {
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "model-x",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": finish_reason,
                    "message": {"role": "assistant", "content": '{"p_yes": 62, "text": "ok"}', "refusal": refusal},
                }
            ],
            "usage": {
                "prompt_tokens": 1000,
                "completion_tokens": 40,
                "total_tokens": 1040,
                "prompt_tokens_details": {"cached_tokens": 768},
            },
        }
    )


def _openai(recorder: _Recorder) -> OpenAIProvider:
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=recorder)))
    return OpenAIProvider(cast(openai.AsyncOpenAI, client))


# ---------- Anthropic ----------


def test_anthropic_maps_response_and_usage() -> None:
    rec = _Recorder(_anthropic_message())
    result = asyncio.run(_anthropic(rec).complete(_request()))
    assert result.text == '{"p_yes": 62, "text": "ok"}'
    assert result.stop == "ok"
    assert result.usage == Usage(input_tokens=1020, output_tokens=40, cache_read_tokens=900, cache_write_tokens=20)


def test_anthropic_request_shape_follows_pipeline_notes() -> None:
    rec = _Recorder(_anthropic_message())
    asyncio.run(_anthropic(rec).complete(_request(effort="medium")))
    kw = rec.kwargs[0]
    assert kw["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert kw["messages"] == [{"role": "user", "content": "user turn"}]
    assert kw["output_config"]["effort"] == "medium"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert set(kw["output_config"]["format"]["schema"]["properties"]) == {"p_yes", "text"}
    assert "temperature" not in kw
    assert "tool_choice" not in kw


def test_anthropic_system_block_is_byte_identical_across_tickers() -> None:
    rec = _Recorder(_anthropic_message())
    provider = _anthropic(rec)
    asyncio.run(provider.complete(_request(user="ticker TCS, nonce a1")))
    asyncio.run(provider.complete(_request(user="ticker INFY, nonce b2")))
    assert rec.kwargs[0]["system"] == rec.kwargs[1]["system"]
    assert rec.kwargs[0]["messages"] != rec.kwargs[1]["messages"]


def test_anthropic_sends_assistant_turns_for_repairs() -> None:
    rec = _Recorder(_anthropic_message())
    req = ProviderRequest(
        "judge",
        "m",
        "S",
        (Message("user", "u"), Message("assistant", "bad"), Message("user", "fix")),
        Verdict,
        9,
        "low",
    )
    asyncio.run(_anthropic(rec).complete(req))
    assert [m["role"] for m in rec.kwargs[0]["messages"]] == ["user", "assistant", "user"]


@pytest.mark.parametrize(
    ("stop_reason", "expected"),
    [("refusal", "refusal"), ("max_tokens", "max_tokens"), ("model_context_window_exceeded", "max_tokens")],
)
def test_anthropic_failed_stop_reasons(stop_reason: str, expected: str) -> None:
    result = asyncio.run(_anthropic(_Recorder(_anthropic_message(stop_reason))).complete(_request()))
    assert result.stop == expected


def test_anthropic_errors_map_to_contract_errors() -> None:
    req = httpx2.Request("POST", "https://api.invalid")
    with pytest.raises(LLMTimeout):
        asyncio.run(_anthropic(_Recorder(error=anthropic.APITimeoutError(request=req))).complete(_request()))
    with pytest.raises(LLMUnavailable) as err:
        asyncio.run(_anthropic(_Recorder(error=anthropic.APIConnectionError(request=req))).complete(_request()))
    assert err.value.status == 503
    assert err.value.code == "llm_unavailable"


# ---------- OpenAI ----------


def test_openai_maps_response_and_usage() -> None:
    rec = _Recorder(_openai_completion())
    result = asyncio.run(_openai(rec).complete(_request()))
    assert result.text == '{"p_yes": 62, "text": "ok"}'
    assert result.stop == "ok"
    assert result.usage == Usage(input_tokens=1000, output_tokens=40, cache_read_tokens=768)


def test_openai_request_uses_strict_json_schema_and_a_stable_cache_key() -> None:
    rec = _Recorder(_openai_completion())
    provider = _openai(rec)
    asyncio.run(provider.complete(_request(user="TCS")))
    asyncio.run(provider.complete(_request(user="INFY")))
    kw = rec.kwargs[0]
    assert kw["messages"][0] == {"role": "system", "content": "SYSTEM"}
    assert kw["response_format"]["json_schema"]["name"] == "Verdict"
    assert kw["response_format"]["json_schema"]["strict"] is True
    assert kw["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert kw["prompt_cache_key"] == rec.kwargs[1]["prompt_cache_key"]
    assert "temperature" not in kw


def test_openai_assistant_turns_are_kept() -> None:
    rec = _Recorder(_openai_completion())
    req = ProviderRequest("j", "m", "S", (Message("user", "u"), Message("assistant", "a")), Verdict, 9, "low")
    asyncio.run(_openai(rec).complete(req))
    assert [m["role"] for m in rec.kwargs[0]["messages"]] == ["system", "user", "assistant"]


@pytest.mark.parametrize(
    ("finish", "refusal", "expected"),
    [("length", None, "max_tokens"), ("content_filter", None, "refusal"), ("stop", "I can't help", "refusal")],
)
def test_openai_failed_stops(finish: str, refusal: str | None, expected: str) -> None:
    result = asyncio.run(_openai(_Recorder(_openai_completion(finish, refusal))).complete(_request()))
    assert result.stop == expected


def test_openai_without_usage_counts_zero() -> None:
    completion = _openai_completion()
    completion.usage = None  # type: ignore[attr-defined]
    result = asyncio.run(_openai(_Recorder(completion)).complete(_request()))
    assert result.usage == Usage()


def test_openai_errors_map_to_contract_errors() -> None:
    req = httpx2.Request("POST", "https://api.invalid")
    with pytest.raises(LLMTimeout):
        asyncio.run(_openai(_Recorder(error=openai.APITimeoutError(request=req))).complete(_request()))
    with pytest.raises(LLMUnavailable):
        asyncio.run(_openai(_Recorder(error=openai.APIConnectionError(request=req))).complete(_request()))


# ---------- choosing a provider ----------


@pytest.mark.parametrize(("name", "cls"), [("anthropic", AnthropicProvider), ("openai", OpenAIProvider)])
def test_llm_provider_env_picks_the_provider(name: str, cls: type, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER=name)
    provider = get_provider()
    assert isinstance(provider, cls)
    assert get_provider() is provider  # built once


def test_switching_provider_is_an_env_change(set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="anthropic")
    assert isinstance(get_provider(), AnthropicProvider)
    set_env(LLM_PROVIDER="openai")
    assert isinstance(get_provider(), OpenAIProvider)


def test_unknown_provider_is_unavailable(set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="mystery")
    with pytest.raises(LLMUnavailable):
        get_provider()


def test_set_provider_overrides_and_resets(set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="anthropic")
    fake = FakeProvider()
    set_provider(fake)
    assert get_provider() is fake
    set_provider(None)
    assert isinstance(get_provider(), AnthropicProvider)


# ---------- the real SDK clients are never built in tests ----------


@pytest.mark.parametrize(("cls", "env"), [(AnthropicProvider, "ANTHROPIC_API_KEY"), (OpenAIProvider, "OPENAI_API_KEY")])
def test_no_key_fails_fast_without_building_a_client(
    cls: ProviderClass, env: str, set_env: Callable[..., None]
) -> None:
    set_env(LLM_PROVIDER=cls.name, **{env: None})
    with pytest.raises(LLMUnavailable, match="No API key"):
        asyncio.run(cls().complete(_request()))


@pytest.mark.parametrize(("cls", "env"), [(AnthropicProvider, "ANTHROPIC_API_KEY"), (OpenAIProvider, "OPENAI_API_KEY")])
def test_real_sdk_client_is_blocked_in_tests(cls: ProviderClass, env: str, set_env: Callable[..., None]) -> None:
    """Providers build the SDK client lazily; the conftest guard makes that construction fail loudly."""
    set_env(LLM_PROVIDER=cls.name, **{env: "test-key-not-real"})
    provider = cls()  # constructing the provider builds no client
    with pytest.raises(AssertionError, match="real .* client in a test"):
        asyncio.run(provider.complete(_request()))
