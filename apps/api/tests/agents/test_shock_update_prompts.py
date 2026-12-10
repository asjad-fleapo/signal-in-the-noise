"""app/agents/shock_update_prompts.py: stable prompts, copy rules, and the strict select / judge-update schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.agents import shock_update_prompts as prompts
from app.agents.prompts import BRIEFS, SYSTEM_PREFIX
from app.guardrails.copy_rules import audit_static
from app.guardrails.injection_scanner import find_instruction

JUDGE = {
    "p_raw": 54,
    "text": "Higher rates weigh on the bank.",
    "for_points": ["Deposits grew.", "Asset quality held."],
    "against_points": ["Funding costs rise.", "Loans re-price slowly."],
    "cited_claim_ids": ["c_07"],
    "main_risk": "A further hike.",
    "suspicious": [],
    "why": "Higher funding costs hit before loans re-price.",
}


def test_prompts_pass_the_copy_rules_and_carry_no_instruction_patterns() -> None:
    assert audit_static(prompts.ALL_PROMPT_TEXT) == {}
    assert [k for k, v in prompts.ALL_PROMPT_TEXT.items() if find_instruction(v)] == []


@pytest.mark.parametrize("side", ["bull", "bear"])
def test_update_prompts_share_the_desk_prefix_and_never_vary(side: prompts.UpdateSide) -> None:
    system = prompts.update_system(side)
    assert system.startswith(SYSTEM_PREFIX)
    assert BRIEFS[side] in system
    assert system.endswith(prompts.UPDATE_INSTRUCTION)
    assert system == prompts.update_system(side)
    assert prompts.JUDGE_UPDATE_SYSTEM.startswith(SYSTEM_PREFIX)
    assert prompts.SELECT_SYSTEM.startswith(SYSTEM_PREFIX)


def test_select_normalises_tickers_and_refuses_extras() -> None:
    out = prompts.SelectOut.model_validate(
        {
            "picks": [{"ticker": " hdfcbank ", "direction": "down", "size": "large", "mechanism": "Rates."}],
            "suspicious": [],
        }
    )
    assert out.picks[0].ticker == "HDFCBANK"
    with pytest.raises(ValidationError):
        prompts.SelectOut.model_validate({"picks": [], "suspicious": [], "extra": 1})


def test_select_limits() -> None:
    pick = {"ticker": "TCS", "direction": "up", "size": "small", "mechanism": "word " * 26}
    with pytest.raises(ValidationError, match="mechanism"):
        prompts.SelectOut.model_validate({"picks": [pick], "suspicious": []})
    ok = {**pick, "mechanism": "Rupee."}
    with pytest.raises(ValidationError, match="picks"):
        prompts.SelectOut.model_validate({"picks": [ok] * 13, "suspicious": []})
    with pytest.raises(ValidationError, match="suspicious"):
        prompts.SelectOut.model_validate({"picks": [], "suspicious": ["x"] * 11})


def test_judge_update_needs_a_short_why() -> None:
    assert prompts.JudgeUpdateOut.model_validate(JUDGE).why == JUDGE["why"]
    with pytest.raises(ValidationError, match="why"):
        prompts.JudgeUpdateOut.model_validate({**JUDGE, "why": "word " * 26})
    with pytest.raises(ValidationError):
        prompts.JudgeUpdateOut.model_validate({k: v for k, v in JUDGE.items() if k != "why"})
