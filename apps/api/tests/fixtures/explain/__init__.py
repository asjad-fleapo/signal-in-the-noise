"""Builders for the Explainer tests (#19): a brief from the seeded HDFCBANK numbers and scripted model replies.

The English reply only uses numbers that are in the seeded published claims, so it passes the number
guard; the Hindi reply keeps the same numbers and its back-translation shares the English words.
"""

from __future__ import annotations

from app.agents.explainer import BackOut, Brief, ExplainOut, HindiOut
from app.domain.models import Claim, Verdict
from tests.fakes import FakeProvider

NAME = "HDFC Bank"

VERDICT = Verdict(
    text="Profit and loan quality improved, but provisions rose this quarter. That is a small edge.",
    receipts=["S1", "S2", "S6"],
    for_points=["Profit is up on a year ago.", "A smaller share of loans has stopped being repaid."],
    against_points=["More money was set aside for bad loans this quarter."],
    suggested_weight_pct=4.0,
    suggested_weight_reason="small edge",
)


def _claim(cid: str, text: str, label: str, support: str = "supported") -> Claim:
    return Claim.model_validate({"id": cid, "agent": "research", "text": text, "support": support, "receipts": [label]})


CLAIMS = [
    _claim("c_06", "Quarterly profit is about 5% higher than a year ago.", "S1"),
    _claim("c_02", "Gross bad loans were 1.11% of gross advances, down from 1.24%.", "S2"),
    _claim("c_08", "Provisions rose about 17% from the previous quarter.", "S6", "reworded"),
]

EN_PARAGRAPHS = [
    "HDFC Bank is like a shop that earns a bit more each year. Quarterly profit is about 5% higher than a "
    "year ago. Bad loans fell to 1.11% of advances.",
    "The risk is money set aside for bad loans. Provisions rose about 17% from the previous quarter. "
    "That could slow profit.",
]
HI_PARAGRAPHS = [
    "HDFC Bank एक दुकान जैसा है जो हर साल थोड़ा ज़्यादा कमाता है। तिमाही मुनाफ़ा पिछले साल से लगभग 5% ज़्यादा है। "
    "फँसे कर्ज़ घटकर 1.11% रह गए।",
    "जोखिम यह है कि खराब कर्ज़ के लिए ज़्यादा पैसा अलग रखा गया। प्रावधान पिछली तिमाही से लगभग 17% बढ़े। इससे मुनाफ़ा धीमा हो सकता है।",
]
BACK_ENGLISH = [
    "HDFC Bank is like a shop that earns a little more each year. Quarterly profit is about 5% higher than "
    "last year. Bad loans fell to 1.11% of advances.",
    "The risk is that more money was set aside for bad loans. Provisions rose about 17% from the previous "
    "quarter. This could slow profit.",
]


def brief(p_yes: int = 56) -> Brief:
    return Brief("HDFCBANK", NAME, p_yes, VERDICT, CLAIMS)


def en_out(paragraphs: list[str] | None = None, ids: list[list[str]] | None = None) -> ExplainOut:
    return ExplainOut(
        paragraphs=paragraphs or EN_PARAGRAPHS,
        paragraph_claim_ids=ids if ids is not None else [["c_06", "c_02"], ["c_08"]],
        analogy="a shop that earns a bit more each year",
        glossary_terms=["npa"],
    )


def hi_out(paragraphs: list[str] | None = None) -> HindiOut:
    return HindiOut(paragraphs=paragraphs or HI_PARAGRAPHS)


def back_out(english: list[str] | None = None, advice_like: bool = False) -> BackOut:
    return BackOut(english=english or BACK_ENGLISH, numbers=["5", "1.11", "17"], advice_like=advice_like)


def script_hindi(fake: FakeProvider) -> FakeProvider:
    """One passing Hindi attempt: the Hindi card and its back-translation."""
    return fake.script("explainer_hi", hi_out()).script("explainer_back", back_out())
