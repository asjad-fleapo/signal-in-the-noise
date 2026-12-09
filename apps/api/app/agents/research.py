"""Research agent: pulls the 5 to 7 facts that matter most from the stock's verified passages.

Step 1 of the agent graph (design/dost/logic/pipeline.md §3), cheap tier. The passages are the stock's
verified pack only; they go in wrapped as data by `isolated_call`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agents.prompts import AgentName, build_task, system_for
from app.agents.schemas import AgentResult, ResearchOut, RunCtx
from app.guardrails.isolation import DocPassage, isolated_call
from app.llm import Tier

AGENT: AgentName = "research"
TIER: Tier = "cheap"


async def run_research(pack: Sequence[DocPassage], ctx: RunCtx) -> AgentResult[ResearchOut]:
    """Ask Research for findings from `pack` (the stock's verified passages). Unknown passage ids are dropped."""
    out, check = await isolated_call(
        AGENT,
        TIER,
        system_for(AGENT),
        build_task(ctx.ticker),
        pack,
        ResearchOut,
        run_id=ctx.run_id,
        ticker=ctx.ticker,
    )
    return AgentResult(out.without_refs(check.unknown_refs), check.quarantine_ids)
