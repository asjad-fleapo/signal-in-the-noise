"""Judge agent: the raw chance from checked claims only (design/dost/logic/pipeline.md §3 step 5).

Strong tier. The Judge sees the published claims (supported, reworded or opinion; never cut), the
Skeptic's discount notes and the price card, wrapped as data. Nothing excluded or unverified reaches
it. It starts at the 50 base rate; a `p_raw` outside [15, 85] is re-run once and then clamped by
`isolated_call`. Claim ids it cites that it was not shown are dropped.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agents.prompts import AgentName, build_task, system_for
from app.agents.schemas import AgentResult, Discount, JudgeOut, RunCtx
from app.domain.models import Claim
from app.guardrails.isolation import DocPassage, isolated_call
from app.llm import Tier

AGENT: AgentName = "judge"
TIER: Tier = "strong"
JUDGE_SUPPORT = frozenset({"supported", "reworded", "opinion"})  # what the Judge may see; never "cut"


def claims_section(claims: Sequence[Claim]) -> list[dict[str, str]]:
    """The claims the Judge may see: published ones only, with their final text (never `original_text`)."""
    return [
        {"id": c.id, "agent": c.agent, "support": c.support, "text": c.text}
        for c in claims
        if c.support in JUDGE_SUPPORT
    ]


async def run_judge(
    published_claims: Sequence[Claim],
    skeptic_notes: Sequence[Discount],
    price_card: DocPassage | None,
    ctx: RunCtx,
) -> AgentResult[JudgeOut]:
    """Ask the Judge for `p_raw` and the verdict. `cited_claim_ids` is cut down to the ids it was shown."""
    claims = claims_section(published_claims)
    sections: dict[str, object] = {
        "claims": claims,
        "skeptic_notes": [n.model_dump() for n in skeptic_notes],
    }
    passages = [price_card] if price_card is not None else []
    out, check = await isolated_call(
        AGENT,
        TIER,
        system_for(AGENT),
        build_task(ctx.ticker, sections),
        passages,
        JudgeOut,
        run_id=ctx.run_id,
        ticker=ctx.ticker,
        judge=True,
    )
    shown = {c["id"] for c in claims}
    cited = [cid for cid in dict.fromkeys(out.cited_claim_ids) if cid in shown]
    return AgentResult(out.model_copy(update={"cited_claim_ids": cited}), check.quarantine_ids)
