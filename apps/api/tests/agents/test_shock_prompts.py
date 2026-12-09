"""app/agents/shock_prompts.py: stable prompts, copy rules and the fixed polite reply."""

from __future__ import annotations

import pytest

from app.agents import shock_prompts as prompts
from app.guardrails.copy_rules import audit_static


def test_prompts_pass_the_copy_rules_and_name_every_universe_ticker() -> None:
    assert audit_static(prompts.ALL_PROMPT_TEXT) == {}
    assert "HDFCBANK: HDFC Bank" in prompts.EXTRACT_SYSTEM
    assert "<doc-" in prompts.EXTRACT_SYSTEM  # the data rule names the wrapper


def test_tasks_quote_the_claim_as_data() -> None:
    task = prompts.corroborate_task('RBI "hikes"', ["25 bps"])
    assert '"key_numbers": ["25 bps"]' in task
    assert prompts.extract_task() == "Describe the item below."


def test_the_fake_fraud_reply_matches_the_spec_copy() -> None:
    reply = prompts.polite_reply(["filing", "outlets"], burst=True, hype=False)
    assert reply["en"] == (
        "Thanks for sharing this. I checked before passing it on: there is no notice on NSE or BSE, "
        "and no trusted news outlet has reported it. It looks like a copy-paste forward. "
        "Let's wait for an official notice before we forward it."
    )
    assert reply["hi"].startswith("शेयर करने के लिए धन्यवाद।")
    assert "कॉपी-पेस्ट" in reply["hi"]


@pytest.mark.parametrize(
    ("missing", "burst", "hype", "expect"),
    [
        ([], False, False, "I could not find it on any official site"),
        (["official"], False, True, "no official site carries it. It reads like a sales pitch."),
        (["official", "filing", "outlets"], False, False, "carries it, there is no notice on NSE or BSE, and no"),
    ],
)
def test_reply_variants(missing: list[prompts.ReplyPart], burst: bool, hype: bool, expect: str) -> None:
    reply = prompts.polite_reply(missing, burst=burst, hype=hype)
    assert expect in reply["en"]
    assert audit_static(reply) == {}
