"""Provider adapters behind one small interface (ADR 0004).

A `Provider` takes a `ProviderRequest` (model, the shared system prompt, the conversation, the output
schema) and returns a `ProviderResult`: the raw JSON text, a normalised stop reason and `Usage`. Prompt
caching, cost accounting, validation and retries live in `app.llm.client` and are written against this
interface only, so `LLM_PROVIDER=anthropic|openai` switches the SDK with no code change.

SDK clients are built lazily on the first call, never at import time, and only here: no other module
imports `anthropic` or `openai` (a test enforces it). Tests swap the provider with `set_provider()`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal, Protocol

import anthropic
import openai
from anthropic.types import MessageParam, OutputConfigParam, TextBlockParam
from openai.lib._pydantic import to_strict_json_schema
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel

from app.core.config import get_settings
from app.llm.errors import LLMTimeout, LLMUnavailable

Effort = Literal["low", "medium"]
Stop = Literal["ok", "refusal", "max_tokens"]


@dataclass(frozen=True)
class Usage:
    """Token counts for one provider call, normalised across providers.

    `input_tokens` counts every prompt token (uncached + cache read + cache write), so the cache-hit
    share is `cache_read_tokens / input_tokens` for every provider.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
        )


@dataclass(frozen=True)
class Message:
    """One conversation turn after the system prompt."""

    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class ProviderRequest:
    """Everything a provider needs for one structured call.

    `system` is the shared, cacheable prefix: byte-identical across tickers (no timestamp, ticker or
    nonce), so provider prompt caching can reuse it. Per-call data goes in `messages`.
    """

    agent: str
    model: str
    system: str
    messages: tuple[Message, ...]
    schema: type[BaseModel]
    max_tokens: int
    effort: Effort


@dataclass(frozen=True)
class ProviderResult:
    """The model's raw JSON text (validated by the client, never here), why it stopped, and its usage."""

    text: str
    stop: Stop
    usage: Usage


class Provider(Protocol):
    """A model provider: one structured-output call in, text + usage out."""

    name: str

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        """Run one call. Raises `LLMTimeout` or `LLMUnavailable` for transport and API errors."""
        ...


class AnthropicProvider:
    """Anthropic Messages API with JSON-schema structured output and a cached system block.

    Per pipeline.md §6: no `temperature` and no forced `tool_choice` (current models reject them);
    effort per tier through `output_config`; `cache_control` on the shared system block.
    """

    name = "anthropic"

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        self._client = client

    def _sdk(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            _require_key()
            self._client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY from the environment
        return self._client

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        """Call `messages.create` and map the response to the common result."""
        system: list[TextBlockParam] = [
            {"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}
        ]
        messages = [_anthropic_message(m) for m in request.messages]
        output_config: OutputConfigParam = {
            "effort": request.effort,
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(request.schema)},
        }
        try:
            resp = await self._sdk().messages.create(
                model=request.model,
                max_tokens=request.max_tokens,
                system=system,
                messages=messages,
                output_config=output_config,
            )
        except anthropic.APITimeoutError as exc:
            raise LLMTimeout() from exc
        except anthropic.AnthropicError as exc:
            raise LLMUnavailable() from exc
        text = "".join(block.text for block in resp.content if block.type == "text")
        u = resp.usage
        cache_read = u.cache_read_input_tokens or 0
        cache_write = u.cache_creation_input_tokens or 0
        return ProviderResult(
            text=text,
            stop=_anthropic_stop(resp.stop_reason),
            usage=Usage(u.input_tokens + cache_read + cache_write, u.output_tokens, cache_read, cache_write),
        )


class OpenAIProvider:
    """OpenAI Chat Completions with a strict JSON-schema response format.

    OpenAI caches long shared prefixes automatically; `prompt_cache_key` (a hash of the system prompt)
    routes calls with the same prefix together. Effort is not sent: non-reasoning models reject it.
    """

    name = "openai"

    def __init__(self, client: openai.AsyncOpenAI | None = None) -> None:
        self._client = client

    def _sdk(self) -> openai.AsyncOpenAI:
        if self._client is None:
            _require_key()
            self._client = openai.AsyncOpenAI()  # reads OPENAI_API_KEY from the environment
        return self._client

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        """Call `chat.completions.create` and map the response to the common result."""
        messages: list[ChatCompletionMessageParam] = [{"role": "system", "content": request.system}]
        messages += [_openai_message(m) for m in request.messages]
        try:
            resp = await self._sdk().chat.completions.create(
                model=request.model,
                messages=messages,
                max_completion_tokens=request.max_tokens,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": request.schema.__name__,
                        "schema": to_strict_json_schema(request.schema),
                        "strict": True,
                    },
                },
                prompt_cache_key=hashlib.sha256(request.system.encode()).hexdigest()[:32],
            )
        except openai.APITimeoutError as exc:
            raise LLMTimeout() from exc
        except openai.OpenAIError as exc:
            raise LLMUnavailable() from exc
        choice = resp.choices[0]
        u = resp.usage
        details = u.prompt_tokens_details if u else None
        usage = Usage(
            input_tokens=u.prompt_tokens if u else 0,
            output_tokens=u.completion_tokens if u else 0,
            cache_read_tokens=(details.cached_tokens or 0) if details else 0,
        )
        stop = _openai_stop(choice.finish_reason, refused=bool(choice.message.refusal))
        return ProviderResult(text=choice.message.content or "", stop=stop, usage=usage)


def _anthropic_message(m: Message) -> MessageParam:
    if m.role == "assistant":
        return {"role": "assistant", "content": m.content}
    return {"role": "user", "content": m.content}


def _openai_message(m: Message) -> ChatCompletionMessageParam:
    if m.role == "assistant":
        return {"role": "assistant", "content": m.content}
    return {"role": "user", "content": m.content}


def _anthropic_stop(reason: str | None) -> Stop:
    """`refusal` and `max_tokens` are failed calls (pipeline.md §6); a context overflow is a cut-off too."""
    if reason == "refusal":
        return "refusal"
    if reason in ("max_tokens", "model_context_window_exceeded"):
        return "max_tokens"
    return "ok"


def _openai_stop(finish_reason: str, *, refused: bool) -> Stop:
    """A refusal message or content filter is a refusal; `length` means the output was cut off."""
    if refused or finish_reason == "content_filter":
        return "refusal"
    if finish_reason == "length":
        return "max_tokens"
    return "ok"


def _require_key() -> None:
    """Fail fast, without a network call, when the configured provider has no API key."""
    if not get_settings().llm.api_key_set:
        raise LLMUnavailable("No API key is set for the AI model, so this step cannot run.")


PROVIDERS: dict[str, type[AnthropicProvider] | type[OpenAIProvider]] = {
    AnthropicProvider.name: AnthropicProvider,
    OpenAIProvider.name: OpenAIProvider,
}

_override: Provider | None = None
_built: dict[str, Provider] = {}


def get_provider() -> Provider:
    """The provider for `get_settings().llm.provider` (built once per name), or the test override."""
    if _override is not None:
        return _override
    name = get_settings().llm.provider
    if name not in _built:
        cls = PROVIDERS.get(name)
        if cls is None:
            raise LLMUnavailable(f"LLM_PROVIDER must be one of {', '.join(sorted(PROVIDERS))}.")
        _built[name] = cls()
    return _built[name]


def set_provider(provider: Provider | None) -> None:
    """Use `provider` for every call (tests), or `None` to go back to the configured one."""
    global _override
    _override = provider
    _built.clear()
