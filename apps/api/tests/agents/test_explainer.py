"""The Explainer against a scripted `fake_llm`: English checks, the number guard, Hindi review, fallbacks."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.agents import explainer
from app.agents.explainer import BackOut, Draft, ExplainOut, HindiOut
from app.guardrails.copy_rules import audit_static
from app.llm import LLMTimeout, LLMUnavailable
from tests.fakes import FakeProvider, Raise
from tests.fixtures.explain import (
    BACK_ENGLISH,
    EN_PARAGRAPHS,
    HI_PARAGRAPHS,
    NAME,
    back_out,
    brief,
    en_out,
    hi_out,
    script_hindi,
)

RUN = "explain:F-0041:v1"


def write_en(fake: FakeProvider, *replies: object, p_yes: int = 56) -> Draft:
    fake.script("explainer", *replies)  # type: ignore[arg-type]
    return asyncio.run(explainer.write_en(brief(p_yes), run_id=RUN))


def en_draft() -> Draft:
    return Draft(list(EN_PARAGRAPHS), [["S1", "S2"], ["S6"]], ["npa"])


# ---------- code-built lines and helpers ----------


@pytest.mark.parametrize("p", [1, 38, 56, 62, 99])
def test_opposite_line_is_built_from_p_yes_in_both_languages(p: int) -> None:
    en, hi = explainer.opposite_line(p, "en"), explainer.opposite_line(p, "hi")
    assert f"a {p} in 100 chance" in en
    assert f"a {100 - p} in 100 chance it doesn't" in en
    assert f"100 में {p} है" in hi
    assert f"यानी 100 में {100 - p} बार" in hi


def test_update_line_only_when_the_chance_moved() -> None:
    assert explainer.update_line(62, 54, "en") == "Update: the chance moved from 62 to 54 in 100."
    assert explainer.update_line(62, 54, "hi") == "अपडेट: संभावना 100 में 62 से बदलकर 54 हो गई।"
    assert explainer.update_line(None, 54, "en") is None
    assert explainer.update_line(54, 54, "en") is None


def test_numbers_reads_devanagari_digits_and_skips_labels() -> None:
    assert explainer.numbers("₹3,573.62 crore, 5% in Q2 FY27 [S1], ६२ in 100.") == ["3573.62", "5", "62", "100"]


def test_allowed_numbers_cover_claims_verdict_chance_and_horizon() -> None:
    allowed = brief(56).allowed_numbers()
    assert {"5", "1.11", "1.24", "17", "56", "44", "100", "4", "20"} <= allowed
    assert "38" not in allowed


def test_overlap_and_stems() -> None:
    assert explainer.overlap("Profits are rising", "profit rises") == 1.0
    assert explainer.overlap("", "anything") == 1.0
    assert explainer.overlap("bank profit rose", "weather was sunny") == 0.0


def test_prompts_are_stable_and_pass_the_copy_rules() -> None:
    assert audit_static(list(explainer.STATIC_TEXT)) == {}
    for system in (explainer.EN_SYSTEM, explainer.HI_SYSTEM, explainer.BACK_SYSTEM):
        assert "HDFCBANK" not in system
        assert "{" not in system


def test_user_prompt_holds_only_verdict_and_published_claims() -> None:
    prompt = brief().user_prompt()
    data = json.loads(prompt.split("<data>\n", 1)[1].rsplit("\n</data>", 1)[0])
    assert data["company"] == NAME
    assert [c["id"] for c in data["claims"]] == ["c_06", "c_02", "c_08"]
    assert set(data) == {"company", "ticker", "verdict", "for_points", "against_points", "claims"}


# ---------- English ----------


def test_write_en_passes_a_clean_draft_through(fake_llm: FakeProvider) -> None:
    draft = write_en(fake_llm, en_out())
    assert draft.paragraphs == EN_PARAGRAPHS
    assert draft.receipts == [["S1", "S2"], ["S6"]]
    assert draft.glossary_keys[0] == "npa"
    assert draft.reviewed
    assert draft.cacheable
    request = fake_llm.calls_for("explainer")[0]
    assert request.system == explainer.EN_SYSTEM
    assert request.model


def test_unknown_number_triggers_one_regeneration_that_names_it(fake_llm: FakeProvider) -> None:
    bad = [EN_PARAGRAPHS[0].replace("1.11%", "2.5%"), EN_PARAGRAPHS[1]]
    draft = write_en(fake_llm, en_out(bad), en_out())
    calls = fake_llm.calls_for("explainer")
    assert len(calls) == 2
    retry = calls[1].messages[-1].content
    assert "number not in the data" in retry
    assert "2.5%" in retry
    assert draft.paragraphs == EN_PARAGRAPHS


def test_unknown_number_after_the_retry_is_removed(fake_llm: FakeProvider) -> None:
    bad = [EN_PARAGRAPHS[0].replace("1.11%", "2.5%"), EN_PARAGRAPHS[1]]
    draft = write_en(fake_llm, en_out(bad), en_out(bad))
    assert "2.5" not in " ".join(draft.paragraphs)
    assert draft.paragraphs[0].endswith("higher than a year ago.")
    assert draft.paragraphs[1] == EN_PARAGRAPHS[1]


def test_paragraph_left_empty_by_removal_falls_back_to_the_template(fake_llm: FakeProvider) -> None:
    bad = ["Profit rose 99%.", EN_PARAGRAPHS[1]]
    draft = write_en(fake_llm, en_out(bad), en_out(bad))
    assert draft.paragraphs[0].startswith(f"{NAME}: our AI team sees this: Profit is up on a year ago")
    assert draft.receipts == [["S1", "S2"], []]


def test_broken_structure_after_the_retry_falls_back_to_the_template(fake_llm: FakeProvider) -> None:
    draft = write_en(fake_llm, en_out(ids=[["c_06"]]), en_out(ids=[["c_06"]]))
    assert draft.paragraphs[1] == "The risk: More money was set aside for bad loans this quarter."
    assert draft.cacheable


def test_long_sentences_are_named_in_the_retry_then_accepted(fake_llm: FakeProvider) -> None:
    long = " ".join(["word"] * 30) + "."
    draft = write_en(fake_llm, en_out([long, EN_PARAGRAPHS[1]]), en_out([long, EN_PARAGRAPHS[1]]))
    retry = fake_llm.calls_for("explainer")[1].messages[-1].content
    assert "a sentence has 30 words" in retry
    assert draft.paragraphs[0] == long


def test_unknown_claim_ids_give_no_receipts(fake_llm: FakeProvider) -> None:
    draft = write_en(fake_llm, en_out(ids=[["c_99"], ["c_08", "c_08"]]))
    assert draft.receipts == [[], ["S6"]]


def test_advice_wording_is_regenerated_by_the_copy_filter(fake_llm: FakeProvider) -> None:
    advice = [f"{EN_PARAGRAPHS[0]} You should buy it now.", EN_PARAGRAPHS[1]]
    draft = write_en(fake_llm, en_out(advice), en_out())
    assert len(fake_llm.calls_for("explainer")) == 2
    assert "buy" not in " ".join(draft.paragraphs).lower()


def test_stage_failure_gives_a_cacheable_template(fake_llm: FakeProvider) -> None:
    draft = write_en(fake_llm, "not json", "still not json")
    assert draft.cacheable
    assert draft.paragraphs[0].startswith(NAME)


@pytest.mark.parametrize("exc", [LLMUnavailable(), LLMTimeout()])
def test_unreachable_model_gives_a_template_that_is_not_kept(fake_llm: FakeProvider, exc: Exception) -> None:
    draft = write_en(fake_llm, Raise(exc))
    assert not draft.cacheable
    assert len(draft.paragraphs) == 2


def test_template_without_points_uses_the_verdict_text() -> None:
    b = brief()
    bare = b.verdict.model_copy(update={"for_points": [], "against_points": []})
    draft = explainer.template(explainer.Brief(b.ticker, b.name, 70, bare, b.claims))
    assert draft.paragraphs[0].startswith(f"{NAME}: our AI team sees this: Profit and loan quality improved")
    assert draft.paragraphs[1] == explainer.TEMPLATE_CHANCE.format(p=70)


def test_readability_rules() -> None:
    assert explainer.readability(["Short one. Another short one."], "en") == []
    many = " ".join(
        ["Seventeen words in this sentence make the average too long for a class eight reader today ok."] * 7
    )
    problems = explainer.readability([many], "en")
    assert any("average" in p for p in problems)
    assert any("in total" in p for p in problems)
    assert not any("in total" in p for p in explainer.readability([many], "hi"))


# ---------- Hindi ----------


def test_review_passes_a_faithful_hindi_card() -> None:
    assert explainer.review(EN_PARAGRAPHS, HI_PARAGRAPHS, back_out(), NAME) == []


def test_review_flags_number_drift_advice_shape_meaning_and_name() -> None:
    drifted = [HI_PARAGRAPHS[0].replace("5%", "6%"), HI_PARAGRAPHS[1]]
    assert "numbers differ" in explainer.review(EN_PARAGRAPHS, drifted, back_out(), NAME)[0]
    assert any("advice" in p for p in explainer.review(EN_PARAGRAPHS, HI_PARAGRAPHS, back_out(advice_like=True), NAME))
    banned = [HI_PARAGRAPHS[0] + " अभी खरीदें।", HI_PARAGRAPHS[1]]
    assert any("advice" in p for p in explainer.review(EN_PARAGRAPHS, banned, back_out(), NAME))
    assert any("one Hindi paragraph" in p for p in explainer.review(EN_PARAGRAPHS, HI_PARAGRAPHS[:1], back_out(), NAME))
    off = back_out([BACK_ENGLISH[0], "The weather is sunny and calm today with a light wind."])
    assert explainer.review(EN_PARAGRAPHS, HI_PARAGRAPHS, off, NAME) == [
        "Hindi paragraph 2 drifts from the English meaning"
    ]
    unnamed_hi = [HI_PARAGRAPHS[0].replace("HDFC Bank", "यह बैंक"), HI_PARAGRAPHS[1]]
    unnamed_back = back_out([BACK_ENGLISH[0].replace("HDFC Bank", "This bank"), BACK_ENGLISH[1]])
    assert explainer.review(EN_PARAGRAPHS, unnamed_hi, unnamed_back, NAME) == [f"the Hindi text must name {NAME}"]


def test_write_hi_reviewed_when_the_back_translation_passes(fake_llm: FakeProvider) -> None:
    script_hindi(fake_llm)
    draft = asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN))
    assert draft.paragraphs == HI_PARAGRAPHS
    assert draft.reviewed
    assert draft.receipts == [["S1", "S2"], ["S6"]]
    assert draft.glossary_keys == ["npa"]
    back_request = fake_llm.calls_for("explainer_back")[0]
    assert "HDFC Bank is like a shop" not in back_request.messages[0].content  # the checker never sees the English


def test_failed_back_translation_regenerates_once_then_serves_unreviewed(fake_llm: FakeProvider) -> None:
    drifted = hi_out([HI_PARAGRAPHS[0].replace("5%", "6%"), HI_PARAGRAPHS[1]])
    fake_llm.script("explainer_hi", drifted, drifted).script("explainer_back", back_out(), back_out())
    draft = asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN))
    assert len(fake_llm.calls_for("explainer_hi")) == 2
    assert "numbers differ" in fake_llm.calls_for("explainer_hi")[1].messages[-1].content
    assert not draft.reviewed
    assert draft.problems


def test_retry_that_passes_is_reviewed(fake_llm: FakeProvider) -> None:
    drifted = hi_out([HI_PARAGRAPHS[0].replace("5%", "6%"), HI_PARAGRAPHS[1]])
    fake_llm.script("explainer_hi", drifted, hi_out()).script("explainer_back", back_out(), back_out())
    assert asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN)).reviewed


def test_hindi_banned_phrase_triggers_a_rewrite(fake_llm: FakeProvider) -> None:
    banned = hi_out([HI_PARAGRAPHS[0] + " आपको अभी खरीदें।", HI_PARAGRAPHS[1]])
    fake_llm.script("explainer_hi", banned, hi_out()).script("explainer_back", back_out())
    draft = asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN))
    hi_calls = fake_llm.calls_for("explainer_hi")
    assert len(hi_calls) == 2
    assert "advice wording" in hi_calls[1].messages[-1].content
    assert "खरीदें" not in " ".join(draft.paragraphs)
    assert draft.reviewed


def test_hindi_with_a_different_paragraph_count_has_empty_receipts(fake_llm: FakeProvider) -> None:
    one = hi_out([HI_PARAGRAPHS[0]])
    one_back = BackOut(english=[BACK_ENGLISH[0]], numbers=[], advice_like=False)
    fake_llm.script("explainer_hi", one, one).script("explainer_back", one_back, one_back)
    draft = asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN))
    assert draft.receipts == [[]]
    assert not draft.reviewed


def test_hindi_model_unavailable_raises(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer_hi", Raise(LLMUnavailable()))
    with pytest.raises(LLMUnavailable):
        asyncio.run(explainer.write_hi(brief(), en_draft(), run_id=RUN))


def test_schemas_reject_bad_shapes() -> None:
    with pytest.raises(ValueError, match="paragraphs"):
        ExplainOut(paragraphs=["one"], paragraph_claim_ids=[[]], analogy="x")
    with pytest.raises(ValueError, match="paragraphs"):
        HindiOut(paragraphs=[])
