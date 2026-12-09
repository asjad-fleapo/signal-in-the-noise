"""app/llm/cost.py: prices, one row per call, run totals and the cache-hit share (pipeline.md §7)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from app.llm.cost import FALLBACK_PRICE, PRICES_USD_PER_MTOK, CallRecord, RunBudget, cost_for, record_call, usd_for
from app.llm.providers import Usage


def test_usd_for_prices_uncached_cache_read_cache_write_and_output() -> None:
    usage = Usage(
        input_tokens=1_000_000, output_tokens=1_000_000, cache_read_tokens=400_000, cache_write_tokens=100_000
    )
    # sonnet: 0.5M uncached x $2 + 0.4M read x $0.10 + 0.1M write x $2 x 1.25 + 1M out x $10
    assert usd_for("claude-sonnet-5-5", usage) == pytest.approx(1.0 + 0.04 + 0.25 + 10.0)


def test_unknown_model_is_priced_conservatively() -> None:
    usage = Usage(input_tokens=1_000_000)
    assert usd_for("mystery-model", usage) == pytest.approx(FALLBACK_PRICE["in"])
    assert FALLBACK_PRICE["out"] == max(p["out"] for p in PRICES_USD_PER_MTOK.values())


def test_empty_run_costs_nothing() -> None:
    assert cost_for(99).model_dump() == {
        "llm_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "inr": 0,
        "usd": 0,
        "seconds": 0,
        "cache_hit_pct": 0,
    }


def test_cost_for_sums_rows_and_computes_cache_hit_pct(set_env: Callable[..., None]) -> None:
    set_env(USD_INR="80")
    haiku = "claude-haiku-5-5"
    record_call(CallRecord(1, "bull", "TCS", haiku, Usage(1_000_000, 100_000, cache_read_tokens=600_000), 1500, False))
    record_call(CallRecord(1, "bull", "TCS", haiku, Usage(1_000_000, 100_000), 5, True))  # local cache hit
    record_call(CallRecord(2, "bear", "TCS", haiku, Usage(5_000, 100), 100, False))  # another run
    cost = cost_for(1)
    assert cost.llm_calls == 2
    assert (cost.input_tokens, cost.output_tokens) == (2_000_000, 200_000)
    # 0.4M x 0.10 + 0.6M x 0.01 + 0.1M x 0.50 = 0.04 + 0.006 + 0.05 = $0.096; the hit is free
    assert cost.usd == pytest.approx(0.096)
    assert cost.inr == pytest.approx(round(0.096 * 80, 2))
    assert cost.seconds == pytest.approx(1.5)
    # (600k provider cache reads + 1M input of the local hit) / 2M input
    assert cost.cache_hit_pct == pytest.approx(80.0)


def test_shock_ids_and_ad_hoc_calls_are_kept_apart() -> None:
    record_call(CallRecord("shock-7", "verifier", None, "gpt-4o-mini", Usage(100, 10), 10, False))
    record_call(CallRecord(None, "explain", "TCS", "gpt-4o-mini", Usage(100, 10), 10, False))
    assert cost_for("shock-7").llm_calls == 1
    assert cost_for(None).llm_calls == 1


def test_run_budget_defaults_to_settings(set_env: Callable[..., None]) -> None:
    set_env(RUN_BUDGET_INR=None)
    budget = RunBudget.for_run(3)
    assert budget.limit_inr == 400
    assert budget.remaining_inr() == 400
    assert not budget.exceeded()
