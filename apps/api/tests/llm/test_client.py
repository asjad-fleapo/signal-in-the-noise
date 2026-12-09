"""app/llm/client.py: cache, cost rows, repair retry, refusals, timeout, budget, copy filter, one call path."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import BaseModel, Field

from app import llm
from app.core.config import DEFAULT_MODELS
from app.guardrails.copy_rules import FALLBACK
from app.llm import client as llm_client
from app.llm.client import cache_key, call
from app.llm.cost import RunBudget, cost_for
from app.llm.errors import LLMTimeout, LLMUnavailable, StageFailed
from app.llm.providers import ProviderRequest, ProviderResult, Usage
from app.store.db import session
from tests.fakes import FakeProvider, Raise, Reply

SYSTEM = "You are the Judge. Weigh the bull and bear cases. Output JSON only."
APP_DIR = Path(__file__).resolve().parents[2] / "app"


class Verdict(BaseModel):
    p_yes: int = Field(ge=1, le=99)
    text: str


GOOD = Verdict(p_yes=62, text="Margins improved and debt fell.")


def _call(user: str = "TCS: data", *, agent: str = "judge", ticker: str | None = "TCS", run_id: int = 1) -> Verdict:
    return asyncio.run(call(agent, "strong", SYSTEM, user, Verdict, run_id=run_id, ticker=ticker))


def _rows() -> list[dict[str, object]]:
    with session() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_calls ORDER BY id").fetchall()]


# ---------- happy path, cache and cost rows ----------


def test_returns_a_validated_model_and_writes_one_cost_row(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", Reply(GOOD, usage=Usage(input_tokens=2000, output_tokens=300, cache_read_tokens=1500)))
    assert _call() == GOOD
    (row,) = _rows()
    assert row["run_id"] == 1
    assert row["agent"] == "judge"
    assert row["ticker"] == "TCS"
    assert row["model"] == DEFAULT_MODELS["mesh"]
    assert (row["input_tokens"], row["output_tokens"], row["cache_read_tokens"]) == (2000, 300, 1500)
    assert row["cached"] == 0
    assert isinstance(row["usd"], float)
    assert row["usd"] > 0
    assert row["inr"] == pytest.approx(row["usd"] * 84.92)
    assert isinstance(row["ms"], int)
    assert row["ms"] >= 0


def test_second_identical_call_is_a_free_cache_hit(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", GOOD)
    first = _call()
    second = _call()
    assert first == second == GOOD
    assert len(fake_llm.requests) == 1  # no provider call for the hit
    miss, hit = _rows()
    assert (hit["cached"], hit["inr"], hit["usd"], hit["cache_read_tokens"]) == (1, 0, 0, 0)
    assert hit["input_tokens"] == miss["input_tokens"]  # counted in the cache-hit share


def test_cache_key_covers_model_system_user_and_schema(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", GOOD, GOOD)
    _call("TCS: data")
    _call("INFY: data")  # different user prompt: a miss
    assert len(fake_llm.requests) == 2
    base = cache_key("m", "s", "u", Verdict)
    assert len({base, cache_key("m2", "s", "u", Verdict), cache_key("m", "s2", "u", Verdict)}) == 3
    assert cache_key("m", "s", "u2", Verdict) != base
    assert cache_key("m", "s", "u", GOOD.__class__) == base


def test_stale_cache_entry_that_no_longer_validates_is_a_miss(fake_llm: FakeProvider) -> None:
    key = cache_key(DEFAULT_MODELS["mesh"], SYSTEM, "TCS: data", Verdict)
    with session() as conn:
        conn.execute(
            "INSERT INTO llm_cache (key, response_json, created_at) VALUES (?, ?, 'x')",
            (key, json.dumps({"output": {"p_yes": 500}, "input_tokens": 1})),
        )
    fake_llm.script("judge", GOOD)
    assert _call() == GOOD
    assert len(fake_llm.requests) == 1
    assert _rows()[0]["cached"] == 0


def test_system_prefix_is_byte_identical_across_tickers(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", GOOD, GOOD)
    _call("TCS: nonce 1a2b", ticker="TCS")
    _call("INFY: nonce 9z8y", ticker="INFY")
    first, second = fake_llm.requests
    assert first.system == second.system == SYSTEM
    assert first.messages[0].content != second.messages[0].content


@pytest.mark.parametrize(("tier", "model", "effort"), [("cheap", "cheap-m", "low"), ("strong", "strong-m", "medium")])
def test_tiers_pick_model_and_effort(
    tier: llm.Tier, model: str, effort: str, fake_llm: FakeProvider, set_env: Callable[..., None]
) -> None:
    set_env(LLM_MODEL="strong-m", LLM_MODEL_CHEAP="cheap-m")
    fake_llm.script("bull", GOOD)
    asyncio.run(call("bull", tier, SYSTEM, "u", Verdict, run_id=None))
    req = fake_llm.requests[0]
    assert (req.model, req.effort, req.max_tokens) == (model, effort, 1500)
    assert _rows()[0]["model"] == model


# ---------- bad outputs: one repair, then StageFailed ----------


def test_invalid_json_gets_one_repair_retry_with_the_error(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", "Sure! Here is my answer: p_yes 62", GOOD)
    assert _call() == GOOD
    retry = fake_llm.requests[1]
    assert [m.role for m in retry.messages] == ["user", "assistant", "user"]
    assert retry.messages[1].content == "Sure! Here is my answer: p_yes 62"
    assert "failed validation" in retry.messages[2].content
    assert "Return valid JSON only" in retry.messages[2].content


def test_schema_violation_counts_as_a_bad_output(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", {"p_yes": 150, "text": "x"}, GOOD)
    assert _call() == GOOD
    assert "p_yes" in fake_llm.requests[1].messages[2].content


def test_second_bad_output_raises_stage_failed_and_still_logs_the_spend(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", "not json", "still not json")
    with pytest.raises(StageFailed) as err:
        _call()
    assert err.value.agent == "judge"
    (row,) = _rows()
    assert row["input_tokens"] == 2000  # both attempts are billed
    assert row["cached"] == 0
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0] == 0


def test_stage_failed_logs_the_validation_reason(fake_llm: FakeProvider, caplog: pytest.LogCaptureFixture) -> None:
    fake_llm.script("judge", "not json", "still not json")
    with caplog.at_level(logging.WARNING, logger="app.llm.client"), pytest.raises(StageFailed):
        _call()
    (record,) = [r for r in caplog.records if r.name == "app.llm.client"]
    assert "judge:" in record.getMessage()
    assert "failed validation twice" in record.getMessage()


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refusal_and_max_tokens_are_failures(stop: str, fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", Reply(GOOD, stop=stop), Reply(GOOD, stop=stop))  # type: ignore[arg-type]
    with pytest.raises(StageFailed):
        _call()
    assert len(fake_llm.requests) == 2


def test_refusal_then_valid_output_recovers(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", Reply("", stop="refusal"), GOOD)
    assert _call() == GOOD
    assert "declined" in fake_llm.requests[1].messages[2].content


# ---------- provider errors and timeout ----------


def test_call_over_the_time_limit_raises_llm_timeout(fake_llm: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm_client, "LLM_TIMEOUT_S", 0.01)
    fake_llm.script("judge", Reply(GOOD, delay_s=1.0))
    with pytest.raises(LLMTimeout) as err:
        _call()
    assert (err.value.status, err.value.code) == (504, "llm_timeout")
    assert len(_rows()) == 1


def test_provider_errors_propagate_as_contract_errors(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", Raise(LLMUnavailable()))
    with pytest.raises(LLMUnavailable) as err:
        _call()
    assert (err.value.status, err.value.code) == (503, "llm_unavailable")
    assert _rows()[0]["input_tokens"] == 0


def test_no_more_than_eight_calls_in_flight() -> None:
    class Counting:
        name = "counting"

        def __init__(self) -> None:
            self.now = self.peak = 0

        async def complete(self, request: ProviderRequest) -> ProviderResult:
            self.now += 1
            self.peak = max(self.peak, self.now)
            await asyncio.sleep(0.01)
            self.now -= 1
            return ProviderResult(GOOD.model_dump_json(), "ok", Usage(10, 5))

    provider = Counting()
    llm.set_provider(provider)

    async def many() -> None:
        await asyncio.gather(*(call("bull", "cheap", SYSTEM, f"u{i}", Verdict, run_id=7) for i in range(20)))

    asyncio.run(many())
    assert provider.peak == llm_client.MAX_CONCURRENT_CALLS == 8
    assert cost_for(7).llm_calls == 20


# ---------- the copy filter runs on every output ----------


def test_clean_model_is_applied_to_every_output(fake_llm: FakeProvider) -> None:
    fake_llm.script("bull", Verdict(p_yes=55, text="The stock will rise after results."))
    out = asyncio.run(call("bull", "cheap", SYSTEM, "u", Verdict, run_id=1, ticker="TCS"))
    assert out.text == "The stock may rise after results."
    with session() as conn:
        where = conn.execute("SELECT where_ FROM guardrail_events").fetchone()["where_"]
    assert where == "bull:TCS:text"


def test_cached_output_is_the_cleaned_one(fake_llm: FakeProvider) -> None:
    fake_llm.script("bull", Verdict(p_yes=55, text="It will rise."))
    asyncio.run(call("bull", "cheap", SYSTEM, "u", Verdict, run_id=1))
    again = asyncio.run(call("bull", "cheap", SYSTEM, "u", Verdict, run_id=1))
    assert again.text == "It may rise."


def test_advice_wording_gets_one_rewrite(fake_llm: FakeProvider) -> None:
    fake_llm.script("judge", Verdict(p_yes=62, text="You should buy TCS."), GOOD)
    assert _call() == GOOD
    rewrite = fake_llm.requests[1].messages[2].content
    assert rewrite.startswith("Your last output used advice wording:")
    assert "You should" in rewrite


def test_advice_wording_twice_is_dropped(fake_llm: FakeProvider) -> None:
    advice = Verdict(p_yes=62, text="You should buy TCS.")
    fake_llm.script("judge", advice, advice)
    assert _call().text == FALLBACK["en"]
    assert len(fake_llm.requests) == 2


# ---------- budget ----------


def test_budget_stop_trips_once_spend_crosses_the_limit(fake_llm: FakeProvider, set_env: Callable[..., None]) -> None:
    set_env(RUN_BUDGET_INR="1")
    big = Usage(input_tokens=1_000_000, output_tokens=100_000)  # gpt-4.1-mini: $0.40 + $0.16 = $0.56 = ₹47.56
    budget = RunBudget.for_run(5)
    assert budget.limit_inr == 1
    assert not budget.exceeded()
    fake_llm.script("judge", Reply(GOOD, usage=big))
    _call(run_id=5)
    assert budget.spent_inr() == pytest.approx(47.56)
    assert budget.exceeded()
    assert budget.remaining_inr() == 0
    assert not RunBudget.for_run(6).exceeded()  # other runs are unaffected


# ---------- one call path ----------


def test_only_the_llm_package_imports_a_provider_sdk() -> None:
    """Agents must go through `app.llm.call` (and so through the copy filter): no SDK import elsewhere."""
    sdk_import = re.compile(r"^\s*(?:import|from)\s+(?:anthropic|openai)\b", re.MULTILINE)
    offenders = [
        str(path.relative_to(APP_DIR))
        for path in APP_DIR.rglob("*.py")
        if path.parent.name != "llm" and sdk_import.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_package_exports_the_public_interface() -> None:
    assert llm.call is call
    assert {"call", "cost_for", "RunBudget", "StageFailed", "LLMUnavailable", "LLMTimeout"} <= set(llm.__all__)
