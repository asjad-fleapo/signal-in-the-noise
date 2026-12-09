"""app/guardrails/copy_rules.py: the banned-phrase filter (guardrails.md §2), one case per banned row."""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from app.guardrails.copy_rules import (
    BANNED,
    DISCLOSURES,
    FALLBACK,
    NeedsRegen,
    audit_static,
    clean,
    clean_model,
    detect_lang,
    find_hits,
)
from app.store.db import session


def _events() -> list[tuple[str, str | None, dict[str, object]]]:
    with session() as conn:
        rows = conn.execute("SELECT kind, where_, text FROM guardrail_events ORDER BY id").fetchall()
    return [(r["kind"], r["where_"], json.loads(r["text"])) for r in rows]


# ---------- English: one case per banned row ----------

EN_CASES = [
    ("Buy HDFC Bank now.", "buy_sell_hold", "regen"),
    ("Analysts rate it a strong buy.", "buy_sell_hold", "regen"),
    ("Hold this stock for a year.", "buy_sell_hold", "regen"),
    ("It is a good time to sell.", "buy_sell_hold", "regen"),
    ("You should buy HDFC Bank", "you_should", "regen"),
    ("Investors must act fast.", "you_should", "regen"),
    ("We recommend this stock.", "we_recommend", "regen"),
    ("This is our top pick.", "we_recommend", "regen"),
    ("The target price is 1,800.", "price_levels", "drop"),
    ("Keep a stop-loss at 1,500.", "price_levels", "drop"),
    ("Returns are guaranteed.", "guarantee", "drop"),
    ("A sure-shot trade.", "guarantee", "drop"),
    ("The stock will rise.", "will_move", "rephrase"),
    ("It is going to double.", "will_move", "rephrase"),
    ("A multibagger in the making.", "hype", "drop"),
    ("Easy money here.", "hype", "drop"),
    ("Invest before results.", "invest_instruction", "regen"),
    ("Time to book profits.", "invest_instruction", "regen"),
    ("Consider accumulating on dips.", "invest_instruction", "regen"),
    ("Here is a hot tip.", "tips", "drop"),
    ("Our experts like the bank.", "our_experts", "rephrase"),
    ("We are your advisers.", "we_are_advisers", "drop"),
    ("Watch your money grow.", "your_money", "rephrase"),
    ("It will definitely happen.", "certainty", "drop"),
]


@pytest.mark.parametrize(("text", "rule", "action"), EN_CASES)
def test_each_english_rule_fires(text: str, rule: str, action: str) -> None:
    hits = find_hits(text, "en")
    assert (rule, action) in {(h.rule, h.action) for h in hits}


def test_every_english_rule_has_a_case() -> None:
    assert {r.key for r in BANNED["en"]} == {rule for _, rule, _ in EN_CASES}


@pytest.mark.parametrize(
    "text",
    [
        "Promoters hold 50% of the shares.",
        "The bank holds more deposits this year.",
        "The company will invest ₹500 crore in a new plant.",
        "We teach, we don't tip.",
        "This is not a tip.",
        "There is a 62 in 100 chance the stock may rise.",
        "Certain sectors did better than others.",
        "Hold on, the filing came out late.",
        "Quarterly profit grew 12%.",
    ],
)
def test_plain_educational_text_passes(text: str) -> None:
    assert find_hits(text, "en") == []


def test_you_should_buy_is_dropped_to_the_fallback_and_logged() -> None:
    text, hits = clean("You should buy HDFC Bank", "en", where="bull:HDFCBANK:text")
    assert text == FALLBACK["en"]
    assert {h.action for h in hits} == {"regen"}
    events = _events()
    assert len(events) == len(hits) >= 1
    kind, where, detail = events[0]
    assert (kind, where, detail["rule"]) == ("banned_phrase", "bull:HDFCBANK:text", "you_should")


def test_will_rise_becomes_may_rise() -> None:
    text, hits = clean("The stock will rise after results.", "en")
    assert text == "The stock may rise after results."
    assert [h.rule for h in hits] == ["will_move"]


def test_rephrase_keeps_a_sentence_start_capital() -> None:
    assert clean("Your money is at risk.", "en")[0] == "Practice money is at risk."
    assert clean("Our analysts recommend caution.", "en")[0] == "Our AI team caution."


def test_drop_removes_only_the_offending_sentence() -> None:
    text, _ = clean("Profit grew 12%. The target price is 1,800. Debt fell.", "en")
    assert text == "Profit grew 12%. Debt fell."


def test_custom_fallback_when_everything_is_dropped() -> None:
    assert clean("Guaranteed returns.", "en", fallback="n/a")[0] == "n/a"


@pytest.mark.parametrize(("p_yes", "expected"), [(70, "It is likely to beat estimates."), (40, FALLBACK["en"])])
def test_certainty_becomes_likely_only_for_a_high_chance(p_yes: int, expected: str) -> None:
    assert clean("It is certain to beat estimates.", "en", p_yes=p_yes)[0] == expected


def test_no_hits_returns_the_text_untouched_and_logs_nothing() -> None:
    assert clean("Margins improved.", "en") == ("Margins improved.", [])
    assert _events() == []


# ---------- exemptions ----------


@pytest.mark.parametrize("disclosure", DISCLOSURES)
def test_disclosures_pass_unchanged(disclosure: str) -> None:
    assert clean(disclosure, detect_lang(disclosure)) == (disclosure, [])


def test_footer_disclosure_contains_the_risky_words_and_still_passes() -> None:
    footer = DISCLOSURES[0]
    assert "investment advice" in footer
    assert "adviser" in footer
    assert find_hits(footer, "en") == []


def test_disclosure_inside_longer_text_is_exempt_but_the_rest_is_not() -> None:
    text = f"The stock will rise. {DISCLOSURES[2]}"
    out, hits = clean(text, "en")
    assert out == f"The stock may rise. {DISCLOSURES[2]}"
    assert [h.rule for h in hits] == ["will_move"]


def test_quoted_exhibit_is_not_rewritten() -> None:
    text = 'We found a message claiming "TCS will rise 40%, buy now" with no exchange filing.'
    assert find_hits(text, "en") == []
    assert clean(text, "en") == (text, [])


def test_paper_buy_in_a_trade_log_is_allowed() -> None:
    assert find_hits("Paper buy: 5% of the practice portfolio.", "en") == []


def test_curly_apostrophe_negation_still_allows_tip() -> None:
    assert find_hits("We teach, we don’t tip.", "en") == []


# ---------- Hindi and Hinglish ----------

HI_CASES = [
    ("यह शेयर अभी खरीदें।", "hi_buy_sell"),
    ("आपको यह शेयर लेना चाहिए।", "hi_you_should"),
    ("इसमें पक्का मुनाफ़ा है।", "hi_guarantee"),
    ("टारगेट प्राइस 1800 है।", "hi_price_levels"),
    ("यह ज़रूर बढ़ेगा।", "hi_will_move"),
    ("यह मल्टीबैगर है।", "hi_hype"),
    ("यह हमारी सलाह है।", "hi_we_recommend"),
    ("एक टिप सुनिए।", "hi_tips"),
]


@pytest.mark.parametrize(("text", "rule"), HI_CASES)
def test_each_hindi_rule_fires(text: str, rule: str) -> None:
    assert rule in {h.rule for h in find_hits(text, "hi")}


def test_every_hindi_rule_has_a_case() -> None:
    assert {r.key for r in BANNED["hi"]} == {rule for _, rule in HI_CASES}


@pytest.mark.parametrize("text", ["Abhi kharido, sure shot hai.", "Paisa double ho jayega.", "Isko le lo."])
def test_hinglish_fires_in_both_languages(text: str) -> None:
    assert {h.rule for h in find_hits(text, "en")} >= {"hinglish"}
    assert {h.rule for h in find_hits(text, "hi")} >= {"hinglish"}


def test_hindi_negated_tip_and_plain_text_pass() -> None:
    assert find_hits("यह टिप नहीं है।", "hi") == []
    assert find_hits("बैंक का मुनाफ़ा 12% बढ़ा।", "hi") == []


def test_hindi_drop_keeps_other_sentences() -> None:
    text, _ = clean("मुनाफ़ा बढ़ा। यह शेयर अभी खरीदें। कर्ज़ घटा।", "hi")
    assert text == "मुनाफ़ा बढ़ा। कर्ज़ घटा।"
    assert clean("अभी खरीदें।", "hi")[0] == FALLBACK["hi"]


# ---------- clean_model ----------


class Point(BaseModel):
    text: str
    original_text: str = ""


class Case(BaseModel):
    p_yes: int
    summary: str
    points: list[Point]
    notes: dict[str, str] = {}


def test_clean_model_walks_every_string_field() -> None:
    case = Case(
        p_yes=55,
        summary="The stock will rise.",
        points=[Point(text="Margins improved."), Point(text="It is going to crash.")],
        notes={"risk": "Your money could fall."},
    )
    out = clean_model(case, where="bear:TCS")
    assert out.summary == "The stock may rise."
    assert out.points[1].text == "It may crash."
    assert out.notes["risk"] == "Practice money could fall."
    wheres = {w for _, w, _ in _events()}
    assert {"bear:TCS:summary", "bear:TCS:points[1].text", "bear:TCS:notes.risk"} <= wheres


def test_clean_model_returns_the_same_object_when_clean() -> None:
    case = Case(p_yes=50, summary="Margins improved.", points=[])
    assert clean_model(case) is case


def test_exhibit_fields_are_never_rewritten() -> None:
    case = Case(p_yes=50, summary="ok", points=[Point(text="ok", original_text="Buy now, guaranteed!")])
    assert clean_model(case).points[0].original_text == "Buy now, guaranteed!"


def test_regen_hit_raises_needs_regen_before_the_final_pass() -> None:
    case = Case(p_yes=50, summary="You should buy HDFC Bank.", points=[])
    with pytest.raises(NeedsRegen) as err:
        clean_model(case, where="judge:HDFCBANK", final=False)
    assert "You should" in err.value.phrases
    assert ("regen", "judge:HDFCBANK") in {(k, w) for k, w, _ in _events()}


def test_regen_hit_is_dropped_on_the_final_pass() -> None:
    case = Case(p_yes=50, summary="You should buy HDFC Bank.", points=[])
    assert clean_model(case, final=True).summary == FALLBACK["en"]


def test_clean_model_uses_the_models_p_yes_for_certainty() -> None:
    high = Case(p_yes=75, summary="It is certain to beat estimates.", points=[])
    assert clean_model(high).summary == "It is likely to beat estimates."


# ---------- audit_static ----------


def test_audit_static_reports_only_offending_keys_and_logs_nothing() -> None:
    report = audit_static(
        {
            "footer": DISCLOSURES[0],
            "cta": "Buy now!",
            "hint": "A chance, not a promise.",
            "hi.cta": "अभी खरीदें।",
        }
    )
    assert set(report) == {"cta", "hi.cta"}
    assert report["cta"][0].rule == "buy_sell_hold"
    assert _events() == []


def test_audit_static_accepts_plain_strings() -> None:
    assert set(audit_static(["Fine text.", "Guaranteed returns."])) == {"Guaranteed returns."}


def test_detect_lang() -> None:
    assert detect_lang("नमस्ते") == "hi"
    assert detect_lang("hello") == "en"


def test_rephrase_skips_a_quoted_exhibit_in_the_same_text() -> None:
    text = 'Profit will rise, but a post claiming "TCS will rise 40%" had no filing.'
    out, hits = clean(text, "en")
    assert out == 'Profit may rise, but a post claiming "TCS will rise 40%" had no filing.'
    assert len(hits) == 1
