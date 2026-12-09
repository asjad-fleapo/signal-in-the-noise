"""`call()`: the one path for every model call (design/dost/logic/pipeline.md §6, §7; guardrails.md §2).

    out = await call("bull", "cheap", SYSTEM, user_prompt, BullCase, run_id=run_id, ticker="TCS")

In order, each call:
1. picks the model for the tier (`LLM_MODEL_CHEAP` / `LLM_MODEL`, provider defaults otherwise);
2. looks up `llm_cache` by sha256(model, system, user, schema name): a hit returns the stored, already
   cleaned output and costs ₹0;
3. otherwise calls the provider under a process-wide semaphore (8 in flight) and a 45 s timeout;
4. validates the JSON against `schema`. A bad output (invalid JSON, schema mismatch, refusal, cut off
   at max_tokens) gets one repair retry with the error appended; a second bad output raises
   `StageFailed`. Free text is never parsed;
5. runs `copy_rules.clean_model`; advice wording gets one rewrite request, then is dropped;
6. stores the cleaned output in `llm_cache` and writes exactly one `llm_calls` row (hit, miss or
   failure), with the measured tokens, ₹ and milliseconds. Attempts the provider did not bill (a Mesh
   gateway cache hit) add tokens but no rupees.

`system` must be the shared prefix: identical for every ticker (no timestamp, ticker or nonce), so the
provider can cache it. Put per-stock data and the nonce in `user`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from typing import Literal
from weakref import WeakKeyDictionary

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.guardrails.copy_rules import NeedsRegen, clean_model
from app.llm.cost import CallRecord, RunId, record_call
from app.llm.errors import LLMTimeout, StageFailed
from app.llm.providers import Effort, Message, ProviderRequest, ProviderResult, Usage, get_provider
from app.store.db import session

logger = logging.getLogger(__name__)

Tier = Literal["cheap", "strong"]

MAX_CONCURRENT_CALLS = 4  # provider calls in flight per process (pipeline.md §6)
LLM_TIMEOUT_S = 45.0  # per provider attempt (pipeline.md §6)
DEFAULT_MAX_TOKENS = 1500
EFFORT_BY_TIER: dict[Tier, Effort] = {"cheap": "low", "strong": "medium"}  # pipeline.md §6

REPAIR_PROMPT = "Your last output failed validation: {error}. Return valid JSON only, matching the schema."
REGEN_PROMPT = "Your last output used advice wording: {phrases}. Rewrite without it."
STOP_ERRORS = {
    "refusal": "the model declined to answer",
    "max_tokens": "the output was cut off at the token limit",
}
MAX_ERROR_CHARS = 600  # of a validation error echoed back in the repair prompt

_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()


def model_for(tier: Tier) -> str:
    """The configured model for a tier: `LLM_MODEL` for strong, `LLM_MODEL_CHEAP` for cheap."""
    llm = get_settings().llm
    return llm.model if tier == "strong" else llm.model_cheap


def cache_key(model: str, system: str, user: str, schema: type[BaseModel]) -> str:
    """sha256 over model, system, user and the schema name: the `llm_cache` key."""
    return hashlib.sha256(f"{model}\n{system}\n{user}\n{schema.__name__}".encode()).hexdigest()


def _semaphore() -> asyncio.Semaphore:
    """One semaphore per event loop (tests run several loops; the server runs one)."""
    loop = asyncio.get_running_loop()
    if loop not in _semaphores:
        _semaphores[loop] = asyncio.Semaphore(MAX_CONCURRENT_CALLS)
    return _semaphores[loop]


def _cache_get(key: str) -> tuple[dict[str, object], Usage] | None:
    with session() as conn:
        row = conn.execute("SELECT response_json FROM llm_cache WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    stored = json.loads(row["response_json"])
    usage = Usage(input_tokens=int(stored.get("input_tokens", 0)), output_tokens=int(stored.get("output_tokens", 0)))
    return stored["output"], usage


def _cache_put(key: str, out: BaseModel, usage: Usage) -> None:
    """Store the validated, cleaned output (and its token counts, for the cache-hit share)."""
    payload = {
        "output": out.model_dump(mode="json", by_alias=True),
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
    }
    with session() as conn:
        conn.execute(
            "INSERT INTO llm_cache (key, response_json, created_at) VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(key) DO UPDATE SET response_json = excluded.response_json, created_at = excluded.created_at",
            (key, json.dumps(payload, ensure_ascii=False)),
        )


async def _attempt(request: ProviderRequest) -> ProviderResult:
    """One provider call, bounded by the semaphore and the timeout."""
    async with _semaphore():
        try:
            return await asyncio.wait_for(get_provider().complete(request), timeout=LLM_TIMEOUT_S)
        except TimeoutError as exc:
            raise LLMTimeout() from exc


def _parse[M: BaseModel](result: ProviderResult, schema: type[M]) -> M:
    """Validate the structured output. Refusals, cut-offs, bad JSON and schema errors raise ValueError."""
    if result.stop != "ok":
        raise ValueError(STOP_ERRORS[result.stop])
    try:
        return schema.model_validate_json(result.text)
    except ValidationError as exc:
        raise ValueError(str(exc)[:MAX_ERROR_CHARS]) from exc


async def call[M: BaseModel](
    agent: str,
    tier: Tier,
    system: str,
    user: str,
    schema: type[M],
    *,
    run_id: RunId,
    ticker: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> M:
    """Ask `agent`'s model for a `schema` object; return it validated and cleaned (see the module doc).

    Raises `StageFailed` (two bad outputs), `LLMTimeout` (504) or `LLMUnavailable` (503).
    """
    model = model_for(tier)
    key = cache_key(model, system, user, schema)
    started = time.monotonic()
    usage = billable = Usage()
    cached = False
    try:
        hit = _cache_get(key)
        if hit is not None:
            try:
                out = schema.model_validate(hit[0])
            except ValidationError:
                pass  # the schema changed since this was cached: ask again
            else:
                usage, cached = hit[1], True
                return out
        messages = [Message("user", user)]
        repaired = regenerated = False
        while True:
            request = ProviderRequest(agent, model, system, tuple(messages), schema, max_tokens, EFFORT_BY_TIER[tier])
            result = await _attempt(request)
            usage += result.usage
            if result.billed:
                billable += result.usage
            try:
                parsed = _parse(result, schema)
            except ValueError as exc:
                if repaired:
                    # The reason is otherwise lost: the run log only says the stage failed twice.
                    logger.warning("%s:%s output failed validation twice: %s", agent, ticker or "-", exc)
                    raise StageFailed(agent, str(exc)) from exc
                repaired = True
                messages += [Message("assistant", result.text), Message("user", REPAIR_PROMPT.format(error=exc))]
                continue
            where = f"{agent}:{ticker or '-'}"
            try:
                out = clean_model(parsed, where=where, final=regenerated)
            except NeedsRegen as exc:
                regenerated = True
                phrases = ", ".join(f"'{p}'" for p in exc.phrases)
                messages += [Message("assistant", result.text), Message("user", REGEN_PROMPT.format(phrases=phrases))]
                continue
            _cache_put(key, out, usage)
            return out
    finally:
        ms = int((time.monotonic() - started) * 1000)
        record_call(CallRecord(run_id, agent, ticker, model, usage, ms, cached, billable))
