"""Provider adapters behind one small interface (ADR 0004).

A `Provider` takes a `ProviderRequest` (model, the shared system prompt, the conversation, the output
schema) and returns a `ProviderResult`: the raw JSON text, a normalised stop reason and `Usage`. Prompt
caching, cost accounting, validation and retries live in `app.llm.client` and are written against this
interface only, so `LLM_PROVIDER=mesh|anthropic|openai` switches provider with no code change. `mesh`
(the default, ADR 0006) is the Mesh API gateway, reached through the OpenAI SDK's compatible path.

SDK clients are built lazily on the first call, never at import time, and only here: no other module
imports `anthropic` or `openai` (a test enforces it). Tests swap the provider with `set_provider()`.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from typing import Literal, Protocol, cast
from urllib.parse import urlsplit

import anthropic
import openai
from anthropic.types import MessageParam, OutputConfigParam, TextBlockParam
from openai.lib._pydantic import to_strict_json_schema
from openai.types.chat import (
    ChatCompletion,
    ChatCompletionContentPartTextParam,
    ChatCompletionMessageParam,
    ChatCompletionSystemMessageParam,
)
from openai.types.shared_params import ResponseFormatJSONSchema
from pydantic import BaseModel

from app.core.config import get_settings
from app.llm.errors import LLMTimeout, LLMUnavailable

Effort = Literal["low", "medium"]
Stop = Literal["ok", "refusal", "max_tokens"]

log = logging.getLogger("app.llm")

# Clear messages for the HTTP errors an OpenAI-compatible API returns (Mesh: docs/reference/errors).
# 401/403 name the key variable and are built in `_status_error`; 408/504 become `LLMTimeout`.
STATUS_MESSAGES: dict[int, str] = {
    402: "The AI model's spend limit or prepaid balance is used up, so this step cannot run.",
    404: "The configured AI model was not found. Check LLM_MODEL and LLM_MODEL_CHEAP.",
    400: "The AI model rejected the request.",
    422: "The AI model rejected the request.",
    429: "The AI model is rate limited right now. Please try again in a minute.",
}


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
    """The model's raw JSON text (validated by the client, never here), why it stopped, and its usage.

    `billed` is False for an answer the Mesh gateway served from its own response cache: that call
    is free, so `app.llm.cost` prices it at ₹0.
    """

    text: str
    stop: Stop
    usage: Usage
    billed: bool = True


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
    key_env = "ANTHROPIC_API_KEY"

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        self._client = client

    def _sdk(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(api_key=_require_key(self.key_env))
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
    `MeshProvider` reuses this path against the Mesh gateway, overriding only the hooks below.
    """

    name = "openai"
    key_env = "OPENAI_API_KEY"

    def __init__(self, client: openai.AsyncOpenAI | None = None) -> None:
        self._client = client

    def _sdk(self) -> openai.AsyncOpenAI:
        if self._client is None:
            self._client = self._build_client(_require_key(self.key_env))
        return self._client

    def _build_client(self, api_key: str) -> openai.AsyncOpenAI:
        """The SDK client, built on first use with the key from the environment."""
        return openai.AsyncOpenAI(api_key=api_key)

    async def _create(self, request: ProviderRequest) -> tuple[ChatCompletion, bool]:
        """Send the request; return the completion and whether it was billed (always, on OpenAI)."""
        resp = await self._sdk().chat.completions.create(
            model=request.model,
            messages=_chat_messages(request, _plain_system(request.system)),
            max_completion_tokens=request.max_tokens,
            response_format=_json_schema_format(request.schema),
            prompt_cache_key=hashlib.sha256(request.system.encode()).hexdigest()[:32],
        )
        return resp, True

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        """Call `chat.completions.create` and map the response to the common result."""
        try:
            resp, billed = await self._create(request)
        except openai.APITimeoutError as exc:
            raise LLMTimeout() from exc
        except openai.APIStatusError as exc:
            raise _status_error(self.name, exc, self.key_env) from exc
        except openai.OpenAIError as exc:
            raise LLMUnavailable() from exc
        return _chat_result(resp, billed=billed)


class MeshProvider(OpenAIProvider):
    """The Mesh API gateway (meshapi.ai): one OpenAI-compatible endpoint for every model (ADR 0006).

    Model IDs are `<brand>/<model>` from the Mesh catalog. Differences from plain OpenAI:
    - the key is `MESH_API_KEY` and the base URL `MESH_BASE_URL` (https only, so the key never
      travels in clear text);
    - the shared system block carries `cache_control`, which Mesh forwards to Claude for prompt caching;
    - a response served from the gateway's own cache (`X-Cache: HIT`) is not billed, so it costs ₹0;
    - SDK retries are off: the gateway already retries 408, 429 and 5xx upstream errors.
    """

    name = "mesh"
    key_env = "MESH_API_KEY"

    def _build_client(self, api_key: str) -> openai.AsyncOpenAI:
        base_url = get_settings().llm.mesh_base_url
        if urlsplit(base_url).scheme != "https":
            raise LLMUnavailable("MESH_BASE_URL must be an https URL, so the AI model cannot be reached.")
        return openai.AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    async def _create(self, request: ProviderRequest) -> tuple[ChatCompletion, bool]:
        raw = await self._sdk().chat.completions.with_raw_response.create(
            model=request.model,
            messages=_chat_messages(request, _cached_system(request.system)),
            max_completion_tokens=request.max_tokens,
            response_format=_json_schema_format(request.schema),
        )
        gateway_hit = raw.headers.get("x-cache", "").strip().upper() == "HIT"
        return raw.parse(), not gateway_hit


def _plain_system(system: str) -> ChatCompletionSystemMessageParam:
    return {"role": "system", "content": system}


def _cached_system(system: str) -> ChatCompletionSystemMessageParam:
    """The system prompt as one text part marked for provider prompt caching (Mesh forwards the marker)."""
    part = {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
    return {"role": "system", "content": [cast(ChatCompletionContentPartTextParam, part)]}


def _chat_messages(
    request: ProviderRequest, system: ChatCompletionSystemMessageParam
) -> list[ChatCompletionMessageParam]:
    return [system, *(_openai_message(m) for m in request.messages)]


def _json_schema_format(schema: type[BaseModel]) -> ResponseFormatJSONSchema:
    """A strict JSON-schema response format named after the pydantic model."""
    return {
        "type": "json_schema",
        "json_schema": {"name": schema.__name__, "schema": to_strict_json_schema(schema), "strict": True},
    }


def _chat_result(resp: ChatCompletion, *, billed: bool) -> ProviderResult:
    """Map a chat completion to the common result.

    An unbilled gateway cache hit replays the stored answer without new provider work: its whole
    prompt counts as a cache read (for the hit share) and `billed=False` makes its cost ₹0.
    """
    choice = resp.choices[0]
    u = resp.usage
    details = u.prompt_tokens_details if u else None
    prompt = u.prompt_tokens if u else 0
    if billed:
        cache_read = (details.cached_tokens or 0) if details else 0
        cache_write = int(getattr(details, "cache_write_tokens", None) or 0) if details else 0
    else:
        cache_read, cache_write = prompt, 0
    usage = Usage(
        input_tokens=prompt,
        output_tokens=u.completion_tokens if u else 0,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
    )
    stop = _openai_stop(choice.finish_reason, refused=bool(choice.message.refusal))
    return ProviderResult(text=choice.message.content or "", stop=stop, usage=usage, billed=billed)


def _status_error(provider: str, exc: openai.APIStatusError, key_env: str) -> LLMUnavailable | LLMTimeout:
    """Map an HTTP error from an OpenAI-compatible API to a contract error with a clear message.

    Logs the status, the gateway's error code and request id (for support), never the key.
    """
    code, request_id = _error_ids(exc)
    log.warning("llm %s error: status=%s code=%s request_id=%s", provider, exc.status_code, code, request_id)
    status = exc.status_code
    if status in (408, 504):
        return LLMTimeout()
    message = STATUS_MESSAGES.get(status)
    if status in (401, 403):
        message = f"The AI model rejected the API key (wrong, suspended or not allowed this model). Check {key_env}."
    return LLMUnavailable(message) if message else LLMUnavailable()


def _error_ids(exc: openai.APIStatusError) -> tuple[object, object]:
    """The error code and request id of a failed call, for the log.

    The SDK keeps only the inner `error` object as `exc.body`; Mesh puts `request_id` beside it in
    the envelope (`{"error": {"code": ...}, "request_id": ...}`), so that is read from the response.
    """
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error", body)
    code = error.get("code") if isinstance(error, dict) else None
    request_id: object = exc.request_id
    if request_id is None:
        try:
            envelope = exc.response.json()
        except ValueError:
            envelope = None
        if isinstance(envelope, dict):
            request_id = envelope.get("request_id")
    return code, request_id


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


def _require_key(key_env: str) -> str:
    """The provider's key from the environment. Fails fast, without a network call, when it is unset.

    The message names the variable, never its value.
    """
    key = os.environ.get(key_env, "").strip()
    if not key:
        raise LLMUnavailable(f"No API key is set for the AI model ({key_env} is empty), so this step cannot run.")
    return key


PROVIDERS: dict[str, type[AnthropicProvider] | type[OpenAIProvider]] = {
    AnthropicProvider.name: AnthropicProvider,
    OpenAIProvider.name: OpenAIProvider,
    MeshProvider.name: MeshProvider,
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
