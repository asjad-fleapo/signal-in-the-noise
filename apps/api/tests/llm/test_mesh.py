"""app/llm/providers.py MeshProvider: the Mesh API gateway on the OpenAI-compatible path (issue #40, ADR 0006).

The SDK client is a fake injected into the provider (or a recorder in place of `openai.AsyncOpenAI`);
no test reaches the network.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, cast

import httpx2
import openai
import pytest
from pydantic import BaseModel

from app import llm
from app.core.config import DEFAULT_CHEAP_MODELS, DEFAULT_MESH_BASE_URL, DEFAULT_MODELS, llm_config_from_env
from app.llm.cost import PRICES_USD_PER_MTOK, CallRecord, cost_for, record_call, usd_for
from app.llm.errors import LLMTimeout, LLMUnavailable, StageFailed
from app.llm.providers import (
    MeshProvider,
    Message,
    OpenAIProvider,
    ProviderRequest,
    ProviderResult,
    Usage,
    get_provider,
    set_provider,
)
from app.store.db import session

FAKE_KEY = "rsk_test_not_a_real_key_123"
ANSWER = '{"p_yes": 62, "text": "ok"}'


class Verdict(BaseModel):
    p_yes: int
    text: str


def _request(model: str = "openai/gpt-4.1-nano", user: str = "TCS") -> ProviderRequest:
    return ProviderRequest("judge", model, "SYSTEM", (Message("user", user),), Verdict, 500, "low")


def _completion(
    finish_reason: str = "stop",
    refusal: str | None = None,
    *,
    content: str | None = ANSWER,
    usage: dict[str, Any] | None = None,
) -> openai.types.chat.ChatCompletion:
    return openai.types.chat.ChatCompletion.model_validate(
        {
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "openai/gpt-4.1-nano",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": finish_reason,
                    "message": {"role": "assistant", "content": content, "refusal": refusal},
                }
            ],
            "usage": usage
            if usage is not None
            else {
                "prompt_tokens": 1200,
                "completion_tokens": 50,
                "total_tokens": 1250,
                "prompt_tokens_details": {"cached_tokens": 900, "cache_write_tokens": 200, "cache_write_1h_tokens": 0},
            },
        }
    )


class _RawCreate:
    """Stands in for `client.chat.completions.with_raw_response.create`."""

    def __init__(
        self,
        completion: openai.types.chat.ChatCompletion | None = None,
        *,
        headers: dict[str, str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.completion = completion or _completion()
        self.headers = httpx2.Headers(headers or {})
        self.error = error
        self.kwargs: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> object:
        self.kwargs.append(kwargs)
        if self.error is not None:
            raise self.error
        completion = self.completion
        return SimpleNamespace(headers=self.headers, parse=lambda: completion)


def _mesh(raw: _RawCreate) -> MeshProvider:
    completions = SimpleNamespace(with_raw_response=SimpleNamespace(create=raw))
    return MeshProvider(cast(openai.AsyncOpenAI, SimpleNamespace(chat=SimpleNamespace(completions=completions))))


def _status_error(status: int, code: str = "x", *, text: str | None = None) -> openai.APIStatusError:
    """An HTTP error as the SDK builds it: `body` is the envelope's inner `error` object."""
    envelope = {"error": {"code": code, "message": "nope"}, "request_id": "req_123"}
    request = httpx2.Request("POST", "https://api.meshapi.ai/v1")
    if text is not None:
        return openai.APIStatusError("nope", response=httpx2.Response(status, request=request, text=text), body=text)
    response = httpx2.Response(status, request=request, json=envelope)
    return openai.APIStatusError("nope", response=response, body=envelope["error"])


# ---------- request shape ----------


def test_request_uses_the_mesh_model_id_and_a_strict_json_schema() -> None:
    raw = _RawCreate()
    asyncio.run(_mesh(raw).complete(_request()))
    kw = raw.kwargs[0]
    assert kw["model"] == "openai/gpt-4.1-nano"
    assert kw["max_completion_tokens"] == 500
    fmt = kw["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["name"] == "Verdict"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"]["additionalProperties"] is False
    assert "temperature" not in kw
    assert "prompt_cache_key" not in kw  # an OpenAI-only parameter; Mesh would withhold it


def test_system_block_carries_cache_control_and_is_identical_across_tickers() -> None:
    raw = _RawCreate()
    provider = _mesh(raw)
    asyncio.run(provider.complete(_request(user="ticker TCS, nonce a1")))
    asyncio.run(provider.complete(_request(user="ticker INFY, nonce b2")))
    first, second = raw.kwargs
    assert first["messages"][0] == {
        "role": "system",
        "content": [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}],
    }
    assert first["messages"][0] == second["messages"][0]
    assert first["messages"][1] == {"role": "user", "content": "ticker TCS, nonce a1"}


def test_repair_turns_are_sent_in_order() -> None:
    raw = _RawCreate()
    req = ProviderRequest(
        "j", "m", "S", (Message("user", "u"), Message("assistant", "bad"), Message("user", "fix")), Verdict, 9, "low"
    )
    asyncio.run(_mesh(raw).complete(req))
    assert [m["role"] for m in raw.kwargs[0]["messages"]] == ["system", "user", "assistant", "user"]


# ---------- usage and stop reasons ----------


def test_usage_maps_cache_reads_and_writes() -> None:
    result = asyncio.run(_mesh(_RawCreate()).complete(_request()))
    assert result.text == ANSWER
    assert result.stop == "ok"
    assert result.billed is True
    assert result.usage == Usage(input_tokens=1200, output_tokens=50, cache_read_tokens=900, cache_write_tokens=200)


def test_usage_without_details_or_usage_counts_zero_cache() -> None:
    plain = _completion(usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12})
    assert asyncio.run(_mesh(_RawCreate(plain)).complete(_request())).usage == Usage(10, 2)
    empty = _completion()
    empty.usage = None
    assert asyncio.run(_mesh(_RawCreate(empty)).complete(_request())).usage == Usage()


@pytest.mark.parametrize("header", ["HIT", "hit", " HIT "])
def test_gateway_cache_hit_is_unbilled_and_counts_as_a_full_cache_read(header: str) -> None:
    hit_usage = {
        "prompt_tokens": 1200,
        "completion_tokens": 50,
        "total_tokens": 1250,
        "prompt_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
    }
    raw = _RawCreate(_completion(usage=hit_usage), headers={"X-Cache": header})
    result = asyncio.run(_mesh(raw).complete(_request()))
    assert result.billed is False
    assert result.usage == Usage(input_tokens=1200, output_tokens=50, cache_read_tokens=1200)


def test_no_x_cache_header_means_a_billed_miss() -> None:
    raw = _RawCreate(headers={"X-Request-Id": "abc"})
    assert asyncio.run(_mesh(raw).complete(_request())).billed is True


@pytest.mark.parametrize(
    ("finish", "refusal", "expected"),
    [
        ("stop", None, "ok"),
        ("length", None, "max_tokens"),
        ("content_filter", None, "refusal"),
        ("stop", "I can't help with that", "refusal"),
    ],
)
def test_finish_reasons(finish: str, refusal: str | None, expected: str) -> None:
    raw = _RawCreate(_completion(finish, refusal))
    assert asyncio.run(_mesh(raw).complete(_request())).stop == expected


def test_prose_from_a_model_without_structured_output_is_left_to_the_client_validator() -> None:
    """Mesh can return prose with finish_reason "stop"; the provider passes it on and `call()` rejects it."""
    raw = _RawCreate(_completion(content="Sure! TCS looks fine."))
    result = asyncio.run(_mesh(raw).complete(_request()))
    assert (result.text, result.stop) == ("Sure! TCS looks fine.", "ok")


# ---------- errors ----------


@pytest.mark.parametrize(
    ("status", "code", "fragment"),
    [
        (401, "unauthorized", "MESH_API_KEY"),
        (403, "forbidden", "MESH_API_KEY"),
        (402, "spend_limit_exceeded", "spend limit"),
        (404, "model_not_found", "not found"),
        (422, "validation_error", "rejected the request"),
        (400, "bad_request", "rejected the request"),
        (429, "rate_limit_exceeded", "rate limited"),
        (500, "upstream_error", "not available right now"),
        (503, "service_unavailable", "not available right now"),
    ],
)
def test_http_errors_map_to_llm_unavailable_with_clear_messages(status: int, code: str, fragment: str) -> None:
    with pytest.raises(LLMUnavailable) as err:
        asyncio.run(_mesh(_RawCreate(error=_status_error(status, code))).complete(_request()))
    assert err.value.status == 503
    assert err.value.code == "llm_unavailable"
    assert fragment in err.value.detail


@pytest.mark.parametrize("status", [408, 504])
def test_gateway_timeouts_map_to_llm_timeout(status: int) -> None:
    with pytest.raises(LLMTimeout):
        asyncio.run(_mesh(_RawCreate(error=_status_error(status))).complete(_request()))


def test_transport_errors_map_to_contract_errors() -> None:
    req = httpx2.Request("POST", "https://api.meshapi.ai/v1")
    with pytest.raises(LLMTimeout):
        asyncio.run(_mesh(_RawCreate(error=openai.APITimeoutError(request=req))).complete(_request()))
    with pytest.raises(LLMUnavailable):
        asyncio.run(_mesh(_RawCreate(error=openai.APIConnectionError(request=req))).complete(_request()))


def test_errors_log_the_request_id_and_code_but_never_the_key(
    caplog: pytest.LogCaptureFixture, set_env: Callable[..., None]
) -> None:
    set_env(MESH_API_KEY=FAKE_KEY)
    with caplog.at_level(logging.WARNING, logger="app.llm"), pytest.raises(LLMUnavailable) as err:
        asyncio.run(_mesh(_RawCreate(error=_status_error(401, "unauthorized"))).complete(_request()))
    assert "req_123" in caplog.text
    assert "unauthorized" in caplog.text
    assert FAKE_KEY not in caplog.text
    assert FAKE_KEY not in err.value.detail


def test_request_id_header_and_non_json_bodies_are_logged_safely(caplog: pytest.LogCaptureFixture) -> None:
    err = _status_error(502, text="<html>Bad gateway</html>")
    with caplog.at_level(logging.WARNING, logger="app.llm"), pytest.raises(LLMUnavailable):
        asyncio.run(_mesh(_RawCreate(error=err)).complete(_request()))
    assert "status=502 code=None request_id=None" in caplog.text
    request = httpx2.Request("POST", "https://api.meshapi.ai/v1")
    response = httpx2.Response(429, request=request, headers={"x-request-id": "req_hdr"}, json={"error": {}})
    header_err = openai.APIStatusError("x", response=response, body={})
    with caplog.at_level(logging.WARNING, logger="app.llm"), pytest.raises(LLMUnavailable, match="rate limited"):
        asyncio.run(_mesh(_RawCreate(error=header_err)).complete(_request()))
    assert "request_id=req_hdr" in caplog.text


def test_openai_provider_shares_the_status_mapping() -> None:
    create = _RawCreate(error=_status_error(402, "insufficient_quota"))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with pytest.raises(LLMUnavailable, match="spend limit"):
        asyncio.run(OpenAIProvider(cast(openai.AsyncOpenAI, client)).complete(_request()))


# ---------- the client, the key and provider selection ----------


class _ClientRecorder:
    """Stands in for the `openai.AsyncOpenAI` constructor."""

    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> object:
        self.kwargs = kwargs
        raw = SimpleNamespace(create=_RawCreate())
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(with_raw_response=raw)))


def test_client_uses_the_mesh_key_base_url_and_no_sdk_retries(
    monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    recorder = _ClientRecorder()
    monkeypatch.setattr(openai, "AsyncOpenAI", recorder)
    set_env(LLM_PROVIDER="mesh", MESH_API_KEY=FAKE_KEY, MESH_BASE_URL=None)
    asyncio.run(MeshProvider().complete(_request()))
    assert recorder.kwargs == {"api_key": FAKE_KEY, "base_url": DEFAULT_MESH_BASE_URL, "max_retries": 0}


def test_mesh_base_url_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    recorder = _ClientRecorder()
    monkeypatch.setattr(openai, "AsyncOpenAI", recorder)
    set_env(MESH_API_KEY=FAKE_KEY, MESH_BASE_URL="https://eu.meshapi.example/v1")
    asyncio.run(MeshProvider().complete(_request()))
    assert recorder.kwargs["base_url"] == "https://eu.meshapi.example/v1"


def test_a_non_https_base_url_is_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    recorder = _ClientRecorder()
    monkeypatch.setattr(openai, "AsyncOpenAI", recorder)
    set_env(MESH_API_KEY=FAKE_KEY, MESH_BASE_URL="http://api.meshapi.ai/v1")
    with pytest.raises(LLMUnavailable, match="https") as err:
        asyncio.run(MeshProvider().complete(_request()))
    assert recorder.kwargs == {}  # no client was built, so the key went nowhere
    assert FAKE_KEY not in err.value.detail


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_key_names_mesh_api_key(value: str | None, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="mesh", MESH_API_KEY=value)
    with pytest.raises(LLMUnavailable, match="MESH_API_KEY"):
        asyncio.run(MeshProvider().complete(_request()))


def test_real_sdk_client_is_blocked_in_tests(set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="mesh", MESH_API_KEY=FAKE_KEY)
    with pytest.raises(AssertionError, match="real .* client in a test"):
        asyncio.run(MeshProvider().complete(_request()))


@pytest.mark.parametrize("value", [None, "mesh", "MESH", " Mesh "])
def test_mesh_is_selected_by_env_and_is_the_default(value: str | None, set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER=value)
    assert isinstance(get_provider(), MeshProvider)


def test_switching_away_from_mesh_is_an_env_change(set_env: Callable[..., None]) -> None:
    set_env(LLM_PROVIDER="mesh")
    assert isinstance(get_provider(), MeshProvider)
    set_env(LLM_PROVIDER="openai")
    provider = get_provider()
    assert isinstance(provider, OpenAIProvider)
    assert not isinstance(provider, MeshProvider)


def test_mesh_config_defaults_and_key_env() -> None:
    cfg = llm_config_from_env({"MESH_API_KEY": "x"})
    assert (cfg.provider, cfg.key_env, cfg.api_key_set) == ("mesh", "MESH_API_KEY", True)
    assert (cfg.model, cfg.model_cheap) == ("openai/gpt-4.1-mini", "openai/gpt-4.1-nano")
    assert cfg.mesh_base_url == DEFAULT_MESH_BASE_URL == "https://api.meshapi.ai/v1"
    assert llm_config_from_env({"MESH_BASE_URL": "  "}).mesh_base_url == DEFAULT_MESH_BASE_URL
    assert llm_config_from_env({"LLM_PROVIDER": "openai"}).key_env == "OPENAI_API_KEY"


# ---------- cost: the pricing table and the gateway cache-hit rule ----------


def test_both_mesh_tier_models_are_priced_from_the_catalog() -> None:
    for model in (DEFAULT_MODELS["mesh"], DEFAULT_CHEAP_MODELS["mesh"]):
        assert model in PRICES_USD_PER_MTOK
    mini, nano = PRICES_USD_PER_MTOK["openai/gpt-4.1-mini"], PRICES_USD_PER_MTOK["openai/gpt-4.1-nano"]
    assert mini == {"in": 0.40, "out": 1.60, "cache_read": 0.10, "cache_write": 0.40}
    assert nano == {"in": 0.10, "out": 0.40, "cache_read": 0.03, "cache_write": 0.10}


def test_listed_cache_write_price_is_used() -> None:
    usage = Usage(input_tokens=1_000_000, cache_write_tokens=1_000_000)
    assert usd_for("anthropic/claude-sonnet-5.5", usage) == pytest.approx(2.50)


def test_record_call_charges_only_the_billable_usage(set_env: Callable[..., None]) -> None:
    set_env(USD_INR="80")
    model = "openai/gpt-4.1-nano"
    record_call(CallRecord("r", "bull", "TCS", model, Usage(1_000_000, 0), 10, False, billable=Usage()))
    cost = cost_for("r")
    assert (cost.input_tokens, cost.inr, cost.usd) == (1_000_000, 0, 0)


class _ScriptedProvider:
    """A provider that answers from a list of `ProviderResult`s (here: billed and gateway-cache replies)."""

    name = "scripted"

    def __init__(self, *results: ProviderResult) -> None:
        self.results = list(results)

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        return self.results.pop(0)


def _rows() -> list[dict[str, object]]:
    with session() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_calls ORDER BY id").fetchall()]


def _run_call(*results: ProviderResult) -> Verdict:
    set_provider(_ScriptedProvider(*results))
    try:
        return asyncio.run(llm.call("bull", "cheap", "SYSTEM", "TCS", Verdict, run_id="mesh-run", ticker="TCS"))
    finally:
        set_provider(None)


def test_a_gateway_cache_hit_logs_the_mesh_model_and_tokens_at_zero_rupees() -> None:
    hit = ProviderResult(ANSWER, "ok", Usage(1200, 50, cache_read_tokens=1200), billed=False)
    assert _run_call(hit) == Verdict(p_yes=62, text="ok")
    (row,) = _rows()
    assert row["model"] == DEFAULT_CHEAP_MODELS["mesh"]
    assert (row["input_tokens"], row["output_tokens"], row["cache_read_tokens"]) == (1200, 50, 1200)
    assert (row["usd"], row["inr"], row["cached"]) == (0, 0, 0)


def test_a_billed_mesh_call_logs_rupees_from_the_pricing_table() -> None:
    _run_call(ProviderResult(ANSWER, "ok", Usage(1_000_000, 100_000)))
    (row,) = _rows()
    assert row["usd"] == pytest.approx(0.10 + 0.04)  # gpt-4.1-nano: 1M in x $0.10 + 0.1M out x $0.40
    assert row["inr"] == pytest.approx(float(cast(float, row["usd"])) * 84.92)


def test_only_billed_attempts_cost_money_when_a_repair_hits_the_gateway_cache() -> None:
    bad = ProviderResult("not json", "ok", Usage(1_000_000, 0))
    good_hit = ProviderResult(ANSWER, "ok", Usage(1_000_000, 0, cache_read_tokens=1_000_000), billed=False)
    _run_call(bad, good_hit)
    (row,) = _rows()
    assert row["input_tokens"] == 2_000_000
    assert row["usd"] == pytest.approx(0.10)  # only the first, billed attempt


def test_two_bad_outputs_still_fail_the_stage_and_log_one_row() -> None:
    bad = ProviderResult("Sure! Here you go.", "ok", Usage(10, 2))
    with pytest.raises(StageFailed):
        _run_call(bad, bad)
    assert len(_rows()) == 1
