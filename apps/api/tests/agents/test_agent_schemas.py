"""Validators on the agent output schemas (pipeline.md §4): evidence, chance range, word limits."""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ValidationError

from app.agents.bull import needs_round_two
from app.agents.schemas import (
    DebateOut,
    Discount,
    JudgeOut,
    RawClaim,
    RebuttalOut,
    ResearchOut,
    SkepticOut,
    drop_refs,
    strip_markers,
    word_count,
)


def words(n: int) -> str:
    return " ".join(["word"] * n)


def fact(
    text: str = "Net profit rose 12% in Q2.", ids: list[str] | None = None, quote: str | None = "rose 12%"
) -> RawClaim:
    return RawClaim(text=text, kind="fact", passage_ids=["p1"] if ids is None else ids, quote=quote)


def opinion(text: str = "Demand may cool next quarter.") -> RawClaim:
    return RawClaim(text=text, kind="opinion", passage_ids=[], quote=None)


def debate(**over: object) -> dict[str, object]:
    base: dict[str, object] = {"text": "Margins held up [p:p1].", "claims": [], "p_estimate": 55, "suspicious": []}
    return base | over


def judge(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "p_raw": 55,
        "text": "Slightly better than even.",
        "for_points": ["Profit grew.", "Orders rose."],
        "against_points": ["Costs rose.", "Sector is weak."],
        "cited_claim_ids": ["c_01"],
        "main_risk": "A weak quarter for the sector.",
        "suspicious": [],
    }
    return base | over


# --- RawClaim -----------------------------------------------------------------------------


def test_fact_and_opinion_are_valid() -> None:
    assert fact().kind == "fact"
    assert opinion().passage_ids == []


@pytest.mark.parametrize(
    ("ids", "quote", "error"),
    [
        ([], "rose 12%", "at least one passage id"),
        ([" "], "rose 12%", "at least one passage id"),
        (["p1"], None, "exact quote"),
        (["p1"], "  ", "exact quote"),
    ],
)
def test_fact_without_evidence_fails(ids: list[str], quote: str | None, error: str) -> None:
    with pytest.raises(ValidationError, match=error):
        fact(ids=ids, quote=quote)


@pytest.mark.parametrize(("ids", "quote"), [(["p1"], None), ([], "rose 12%"), (["p1"], "rose 12%")])
def test_opinion_with_evidence_has_it_dropped(ids: list[str], quote: str | None) -> None:
    claim = RawClaim(text="It may help.", kind="opinion", passage_ids=ids, quote=quote)
    assert (claim.passage_ids, claim.quote) == ([], None)


def test_over_long_quote_is_trimmed_to_a_prefix_of_the_original() -> None:
    source = "  ".join(f"w{i}" for i in range(50))
    claim = fact(quote=source)
    assert claim.quote is not None
    assert len(claim.quote.split()) == 40
    assert claim.quote in source  # still an exact substring, so the Verifier can match it
    assert claim.quote.startswith("w0")
    assert claim.quote.endswith("w39")


@pytest.mark.parametrize("quote", ["rose 12%", " ".join(["w"] * 40)])
def test_quote_within_the_limit_is_kept(quote: str) -> None:
    assert fact(quote=quote).quote == quote


@pytest.mark.parametrize("text", ["", "   ", words(41)])
def test_claim_text_must_be_short_and_present(text: str) -> None:
    with pytest.raises(ValidationError, match="claim text"):
        fact(text=text)


def test_word_count() -> None:
    assert word_count("  one two\nthree ") == 3


# --- ResearchOut --------------------------------------------------------------------------


@pytest.mark.parametrize("n", [1, 3, 7])
def test_research_accepts_1_to_7_facts(n: int) -> None:
    assert len(ResearchOut(findings=[fact()] * n, suspicious=[]).findings) == n


@pytest.mark.parametrize("n", [0, 8])
def test_research_rejects_too_few_or_too_many(n: int) -> None:
    with pytest.raises(ValidationError, match="give 1 to 7 findings"):
        ResearchOut(findings=[fact()] * n, suspicious=[])


def test_research_findings_are_facts_only() -> None:
    with pytest.raises(ValidationError, match="every finding must be a fact"):
        ResearchOut(findings=[fact(), fact(), opinion()], suspicious=[])


def test_research_without_refs_drops_facts_left_with_no_passage() -> None:
    out = ResearchOut(findings=[fact(ids=["p1"]), fact(ids=["px"]), fact(ids=["p1", "px"])], suspicious=[])
    cleaned = out.without_refs({"px"})
    assert [c.passage_ids for c in cleaned.findings] == [["p1"], ["p1"]]


# --- DebateOut / RebuttalOut ---------------------------------------------------------------


@pytest.mark.parametrize("p", [1, 50, 99])
def test_debate_accepts_chances_1_to_99(p: int) -> None:
    assert DebateOut.model_validate(debate(p_estimate=p)).p_estimate == p


@pytest.mark.parametrize("p", [0, 100, -5])
def test_debate_rejects_chances_outside_1_to_99(p: int) -> None:
    with pytest.raises(ValidationError, match="p_estimate must be a whole number from 1 to 99"):
        DebateOut.model_validate(debate(p_estimate=p))


def test_debate_turn_word_limit_is_60() -> None:
    assert DebateOut.model_validate(debate(text=words(60)))
    with pytest.raises(ValidationError, match="turn text has 61 words"):
        DebateOut.model_validate(debate(text=words(61)))


def test_rebuttal_word_limit_is_40() -> None:
    assert RebuttalOut.model_validate(debate(text=words(40)))
    with pytest.raises(ValidationError, match="rebuttal text has 41 words"):
        RebuttalOut.model_validate(debate(text=words(41)))


def test_extra_keys_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        DebateOut.model_validate(debate(advice="hold"))


def test_too_many_suspicious_items_fail() -> None:
    with pytest.raises(ValidationError, match="at most 10 suspicious"):
        DebateOut.model_validate(debate(suspicious=["x"] * 11))


def test_debate_without_refs_cleans_claims_and_markers() -> None:
    out = DebateOut.model_validate(
        debate(
            text="Profit rose [p:p1] and orders grew [p:zz].",
            claims=[fact(ids=["zz"]).model_dump(), opinion().model_dump()],
        )
    )
    cleaned = out.without_refs({"zz"})
    assert cleaned.text == "Profit rose [p:p1] and orders grew."
    assert [c.kind for c in cleaned.claims] == ["opinion"]
    assert out.without_refs(()) is not None
    assert isinstance(RebuttalOut.model_validate(debate()).without_refs({"zz"}), RebuttalOut)


def test_drop_refs_and_strip_markers_are_no_ops_without_unknown_ids() -> None:
    claims = [fact()]
    assert drop_refs(claims, ()) is claims
    assert strip_markers("a [p:p1]", set()) == "a [p:p1]"


# --- SkepticOut / Discount -----------------------------------------------------------------


def skeptic(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "text": "Both sides lean on sector news.",
        "claims": [],
        "discount": [{"claim_ref": "bull#1", "reason": "sector-wide, not company-specific"}],
        "excluded_seen": 2,
        "suspicious": [],
    }
    return base | over


def test_skeptic_valid_and_limits() -> None:
    out = SkepticOut.model_validate(skeptic())
    assert out.discount == [Discount(claim_ref="bull#1", reason="sector-wide, not company-specific")]
    with pytest.raises(ValidationError, match="skeptic text has 61 words"):
        SkepticOut.model_validate(skeptic(text=words(61)))
    with pytest.raises(ValidationError, match="excluded_seen cannot be negative"):
        SkepticOut.model_validate(skeptic(excluded_seen=-1))
    with pytest.raises(ValidationError, match="discount reason"):
        SkepticOut.model_validate(skeptic(discount=[{"claim_ref": "bear#1", "reason": words(41)}]))


def test_skeptic_without_refs() -> None:
    out = SkepticOut.model_validate(skeptic(text="Stale [p:old].", claims=[fact(ids=["old"]).model_dump()]))
    cleaned = out.without_refs({"old"})
    assert (cleaned.text, cleaned.claims) == ("Stale.", [])


# --- JudgeOut ------------------------------------------------------------------------------


def test_judge_valid() -> None:
    assert JudgeOut.model_validate(judge()).p_raw == 55


@pytest.mark.parametrize(
    ("over", "error"),
    [
        ({"p_raw": 0}, "p_raw must be a whole number"),
        ({"p_raw": 100}, "p_raw must be a whole number"),
        ({"text": words(71)}, "verdict text has 71 words"),
        ({"for_points": ["Only one."]}, "give 2 to 3 points"),
        ({"against_points": ["a", "b", "c", "d"]}, "give 2 to 3 points"),
        ({"for_points": ["ok", words(31)]}, "point has 31 words"),
        ({"main_risk": words(31)}, "main risk has 31 words"),
    ],
)
def test_judge_rejects_bad_output(over: dict[str, object], error: str) -> None:
    with pytest.raises(ValidationError, match=error):
        JudgeOut.model_validate(judge(**over))


# --- strict schemas and the round-two rule -------------------------------------------------


@pytest.mark.parametrize("model", [RawClaim, ResearchOut, DebateOut, RebuttalOut, SkepticOut, Discount, JudgeOut])
def test_json_schema_is_strict_and_plain(model: type[BaseModel]) -> None:
    schema = model.model_json_schema()
    for definition in [schema, *schema.get("$defs", {}).values()]:
        assert definition["additionalProperties"] is False
        assert set(definition["required"]) == set(definition["properties"])
        for prop in definition["properties"].values():
            assert not {"default", "minimum", "maximum", "maxItems", "minItems", "maxLength"} & set(prop)


@pytest.mark.parametrize(
    ("p_bull", "p_bear", "expected"),
    [(60, 45, False), (61, 45, True), (45, 61, True), (30, 45, False), (50, 50, False), (99, 1, True)],
)
def test_round_two_only_when_gap_exceeds_15(p_bull: int, p_bear: int, expected: bool) -> None:
    assert needs_round_two(p_bull, p_bear) is expected
