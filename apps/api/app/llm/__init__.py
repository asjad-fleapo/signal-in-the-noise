"""The LLM layer: owns every model call (ADR 0004, design/dost/logic/pipeline.md §6-§7).

Agents and services call only `app.llm.call`; nothing else imports a provider SDK. Through that one
path every output is schema-validated, passed through the banned-phrase filter
(`app.guardrails.copy_rules.clean_model`), cached in `llm_cache` and costed in `llm_calls`.

- `call(agent, tier, system, user, schema, *, run_id, ticker=None, max_tokens=1500) -> schema`
- `cost_for(run_id) -> Cost` and `RunBudget` for the `RUN_BUDGET_INR` stop
- errors: `StageFailed`, `LLMUnavailable` (503 `llm_unavailable`), `LLMTimeout` (504 `llm_timeout`)
- `set_provider()` swaps the provider in tests (see `tests/fakes.py`)
"""

from app.llm.client import Tier, call
from app.llm.cost import RunBudget, cost_for
from app.llm.errors import LLMTimeout, LLMUnavailable, StageFailed
from app.llm.providers import set_provider

__all__ = ["LLMTimeout", "LLMUnavailable", "RunBudget", "StageFailed", "Tier", "call", "cost_for", "set_provider"]
