"""Cost accounting for model calls (design/dost/logic/pipeline.md §7).

Every call through `app.llm.call`, cache hits included, writes exactly one `llm_calls` row. Run
totals (`cost_for`) and the budget stop (`RunBudget`) are computed from those rows, so every number
the UI shows about calls, tokens, rupees and cache hits is measured, never a design figure.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings
from app.domain.models import Cost
from app.llm.providers import Usage
from app.store.db import session

RunId = int | str | None  # runs.id for a full run, the shock id for a Market Shock, None for ad-hoc calls

# USD per million tokens: "in" (uncached input), "out", "cache_read" and, where the price list gives
# it, "cache_write" (else `CACHE_WRITE_PRICE_FACTOR` x "in"). Confirm before the demo (pipeline.md §7).
PRICES_USD_PER_MTOK: dict[str, dict[str, float]] = {
    # Mesh gateway IDs (the default provider), from the `pricing` block of
    # GET https://api.meshapi.ai/v1/public/models on 2026-12-09. Mesh returns no cost in the response.
    # OpenAI caches automatically with no write premium, so its cache writes cost the input price.
    "openai/gpt-4.1-mini": {"in": 0.40, "out": 1.60, "cache_read": 0.10, "cache_write": 0.40},
    "openai/gpt-4.1-nano": {"in": 0.10, "out": 0.40, "cache_read": 0.03, "cache_write": 0.10},
    "anthropic/claude-sonnet-5.5": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "anthropic/claude-haiku-4.5": {"in": 1.00, "out": 5.00, "cache_read": 0.10, "cache_write": 1.25},
    "anthropic/claude-haiku-5.5": {"in": 0.10, "out": 0.50, "cache_read": 0.01, "cache_write": 0.125},
    "openai/gpt-4o-mini": {"in": 0.15, "out": 0.60, "cache_read": 0.075},
    # Direct provider IDs (LLM_PROVIDER=anthropic|openai).
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_read": 0.01},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cache_read": 0.10},
    "gpt-4o-mini": {"in": 0.15, "out": 0.60, "cache_read": 0.075},
}
# An unknown model is priced like the most expensive known one, so the budget stop still bites.
FALLBACK_PRICE = max(PRICES_USD_PER_MTOK.values(), key=lambda p: p["out"])
CACHE_WRITE_PRICE_FACTOR = 1.25  # cache writes cost 1.25x the input price (Anthropic) when no price is listed
TOKENS_PER_PRICE_UNIT = 1_000_000


def usd_for(model: str, usage: Usage) -> float:
    """Dollar cost of `usage` on `model`: uncached input + cache reads + cache writes + output."""
    p = PRICES_USD_PER_MTOK.get(model, FALLBACK_PRICE)
    uncached = max(usage.input_tokens - usage.cache_read_tokens - usage.cache_write_tokens, 0)
    total = (
        uncached * p["in"]
        + usage.cache_read_tokens * p["cache_read"]
        + usage.cache_write_tokens * p.get("cache_write", p["in"] * CACHE_WRITE_PRICE_FACTOR)
        + usage.output_tokens * p["out"]
    )
    return total / TOKENS_PER_PRICE_UNIT


@dataclass(frozen=True)
class CallRecord:
    """One row of `llm_calls`.

    `usage` is every token the call processed (it goes in the row); `billable` is the part that was
    charged, when that differs: attempts the Mesh gateway answered from its own cache are free.
    """

    run_id: RunId
    agent: str
    ticker: str | None
    model: str
    usage: Usage
    ms: int
    cached: bool
    billable: Usage | None = None  # None: all of `usage` was billed


def record_call(rec: CallRecord) -> None:
    """Write the `llm_calls` row for one call. A local or gateway cache hit costs nothing (usd = inr = 0)."""
    usd = 0.0 if rec.cached else usd_for(rec.model, rec.usage if rec.billable is None else rec.billable)
    inr = usd * get_settings().usd_inr
    with session() as conn:
        conn.execute(
            "INSERT INTO llm_calls (run_id, agent, ticker, model, input_tokens, output_tokens, cache_read_tokens,"
            " inr, usd, ms, cached) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rec.run_id,
                rec.agent,
                rec.ticker,
                rec.model,
                rec.usage.input_tokens,
                rec.usage.output_tokens,
                rec.usage.cache_read_tokens,
                inr,
                usd,
                rec.ms,
                int(rec.cached),
            ),
        )


def cost_for(run_id: RunId) -> Cost:
    """Totals over a run's `llm_calls` rows.

    `cache_hit_pct = 100 * (provider cache-read tokens + input tokens of local cache hits) / all input
    tokens`; `llm_calls` counts provider calls plus local cache hits; `seconds` is summed model time.
    """
    with session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(input_tokens), 0) AS tin, COALESCE(SUM(output_tokens), 0) AS tout,"
            " COALESCE(SUM(inr), 0) AS inr, COALESCE(SUM(usd), 0) AS usd, COALESCE(SUM(ms), 0) AS ms,"
            " COALESCE(SUM(CASE WHEN cached = 1 THEN input_tokens ELSE cache_read_tokens END), 0) AS hit"
            " FROM llm_calls WHERE run_id IS ?",
            (run_id,),
        ).fetchone()
    tin = int(row["tin"])
    return Cost(
        llm_calls=int(row["n"]),
        input_tokens=tin,
        output_tokens=int(row["tout"]),
        inr=round(float(row["inr"]), 2),
        usd=round(float(row["usd"]), 4),
        seconds=round(int(row["ms"]) / 1000, 1),
        cache_hit_pct=round(100 * int(row["hit"]) / tin, 1) if tin else 0.0,
    )


@dataclass(frozen=True)
class RunBudget:
    """The `RUN_BUDGET_INR` hard stop: once a run's spend crosses it, no new stock starts (run ends partial)."""

    run_id: RunId
    limit_inr: float

    @classmethod
    def for_run(cls, run_id: RunId) -> RunBudget:
        """The budget for `run_id` with the limit from settings."""
        return cls(run_id=run_id, limit_inr=get_settings().run_budget_inr)

    def spent_inr(self) -> float:
        """Rupees spent so far by this run, from `llm_calls`."""
        return cost_for(self.run_id).inr

    def remaining_inr(self) -> float:
        """Rupees left before the stop (never negative)."""
        return max(self.limit_inr - self.spent_inr(), 0.0)

    def exceeded(self) -> bool:
        """True once the spend has reached the limit: the scheduler starts no new stock."""
        return self.spent_inr() >= self.limit_inr
