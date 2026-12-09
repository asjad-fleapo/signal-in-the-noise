"""Publishing (citations.md §3, §5): turn text, stable labels, receipts, the Judge input and verdict check."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest
from pydantic import BaseModel

from app.citations.publish import (
    JudgeClaim,
    TurnDraft,
    assign_labels,
    build_receipts,
    check_verdict,
    chip_for,
    judge_input,
    label_markers,
    label_number,
    publish,
    rewrite_turn,
    settle_judge,
    stray_sentences,
    support_summary,
    to_claim,
)
from app.citations.verifier import ClaimAgent, Note, RawClaim, Verified
from app.domain.models import Bilingual, Claim, Source
from tests.fixtures.citations import NIM, PROFIT, RBI, SECTOR, load_pack

PACK = load_pack()
NIM_TEXT = PACK.passages[NIM].text
SECTOR_TEXT = PACK.passages[SECTOR].text


def supported(ref: str, text: str, pid: str, quote: str, agent: ClaimAgent = "bull") -> Verified:
    start = PACK.passages[pid].text.index(quote)
    raw = RawClaim(text=text, kind="fact", passage_ids=[pid], quote=quote)
    return Verified(ref, agent, raw, "supported", text, passage_id=pid, quote_start=start, quote_end=start + len(quote))


def reworded(ref: str, text: str, new_text: str, pid: str, quote: str, agent: ClaimAgent = "bull") -> Verified:
    base = supported(ref, text, pid, quote, agent)
    return replace(
        base, support="reworded", text=new_text, original_text=text, note="sector-wide, not company-specific"
    )


def cut(ref: str, text: str, agent: ClaimAgent = "bull") -> Verified:
    raw = RawClaim(text=text, kind="fact")
    return Verified(ref, agent, raw, "cut", text, original_text=text, note=Note.NO_SOURCE)


def opinion(ref: str, text: str, agent: ClaimAgent = "bear") -> Verified:
    return Verified(ref, agent, RawClaim(text=text, kind="opinion"), "opinion", text)


NIM_V = supported("k1", "NIM rose to 3.46% in Q2 FY27.", NIM, "margin was 3.46%", agent="research")
PROFIT_V = supported("k2", "Profit was ₹16,821 crore.", PROFIT, "₹16,821 crore", agent="research")
SECTOR_V = reworded(
    "k3",
    f"Deposits are finally catching up at HDFC Bank [p:{SECTOR}].",
    "Sector deposits outpaced loans for a third month.",
    SECTOR,
    "outpaced loan growth for the third straight month",
)
CUT_V = cut("k4", "HDFC Bank is gaining market share in home loans.")
BULL_NIM = supported("k5", f"Margins widened to 3.46% [p:{NIM}].", NIM, "3.46%")
OPINION_V = opinion("k6", "Funding costs rise first for banks.")
VERIFIED = [NIM_V, PROFIT_V, SECTOR_V, CUT_V, BULL_NIM, OPINION_V]

BULL_TURN = TurnDraft(
    id="t1",
    agent="bull",
    round=1,
    text=(
        f"Deposits are finally catching up at HDFC Bank [p:{SECTOR}]. "
        "HDFC Bank is gaining market share in home loans. "
        f"Margins widened to 3.46% [p:{NIM}]."
    ),
    claim_refs=("k3", "k4", "k5"),
)
BEAR_TURN = TurnDraft(id="t2", agent="bear", round=1, text="Funding costs rise first for banks.", claim_refs=("k6",))


# ---------- labels ----------


def test_labels_follow_first_use_and_stay_stable_across_versions() -> None:
    first = assign_labels([NIM, PROFIT, SECTOR, NIM])
    assert first == {NIM: "S1", PROFIT: "S2", SECTOR: "S3"}
    second = assign_labels([SECTOR, RBI, NIM], first)
    assert second == {NIM: "S1", PROFIT: "S2", SECTOR: "S3", RBI: "S4"}


def test_a_new_passage_after_six_labels_becomes_s7() -> None:
    previous = {f"p{i}": f"S{i}" for i in range(1, 7)}
    assert assign_labels(["p2", RBI], previous)[RBI] == "S7"


def test_label_number_rejects_non_labels() -> None:
    assert label_number("S12") == 12
    with pytest.raises(ValueError, match="receipt label"):
        label_number("X1")


# ---------- turn text ----------


def test_rewrite_drops_cut_and_swaps_reworded_sentences() -> None:
    text = rewrite_turn(BULL_TURN.text, [SECTOR_V, CUT_V, BULL_NIM])
    assert text == f"Sector deposits outpaced loans for a third month [p:{SECTOR}]. Margins widened to 3.46% [p:{NIM}]."


def test_rewrite_rebuilds_from_surviving_claims_when_sentences_do_not_map() -> None:
    text = rewrite_turn("One long run-on sentence with no breaks", [SECTOR_V, CUT_V, BULL_NIM])
    assert "market share" not in text
    assert text.startswith("Sector deposits outpaced loans")


def test_rewrite_adds_a_missing_marker_and_strips_opinion_markers() -> None:
    plain = replace(BULL_NIM, claim=RawClaim(text="Margins widened to 3.46%!", kind="fact"))
    op = opinion("k7", f"Rates bite later [p:{RBI}].")
    text = rewrite_turn(f"Margins widened to 3.46%! Rates bite later [p:{RBI}].", [plain, op])
    assert text == f"Margins widened to 3.46% [p:{NIM}]! Rates bite later."


def test_label_markers_maps_known_and_drops_unknown() -> None:
    text = label_markers(f"A [p:{NIM}] and B [p:{RBI}]  here.", {NIM: "S1"})
    assert text == "A [S1] and B here."


# ---------- receipts ----------


def test_receipts_hold_exact_quotes_and_usage_counts() -> None:
    labels = assign_labels([NIM, PROFIT, SECTOR])
    receipts = build_receipts(VERIFIED, labels, PACK)
    assert [r.label for r in receipts] == ["S1", "S2", "S3"]
    for r in receipts:
        assert r.passage.quote == r.passage.text[r.passage.quote_start : r.passage.quote_end]
    nim = receipts[0]
    assert (nim.passage.quote, nim.used_in, nim.chip, nim.is_new) == ("margin was 3.46%", 2, "Q2 results, p.4", None)
    assert nim.plain["en"] == "The exact words from NSE."
    assert receipts[2].chip == "Business news, 8 Dec"


def test_receipts_use_explainer_plain_text_and_mark_new_labels() -> None:
    labels = assign_labels([NIM])
    plain: dict[str, Bilingual] = {NIM: {"en": "Margin went up a little.", "hi": "मार्जिन थोड़ा बढ़ा।"}}
    (receipt,) = build_receipts([NIM_V], labels, PACK, new_labels={"S1"}, plain=plain)
    assert receipt.plain == plain[NIM]
    assert receipt.is_new is True


@pytest.mark.parametrize(
    ("kind", "title", "page", "chip"),
    [
        ("filing", "HDFC Bank Q2 FY27 results", 4, "Q2 results, p.4"),
        ("filing", "Annual report", 0, "Results filing"),
        ("rbi", "Policy", None, "RBI policy, 4 Dec"),
        ("news", "Story", None, "Business news, 4 Dec"),
        ("prices", "Prices", None, "NSE prices, 20 days"),
        ("transcript", "Call", 12, "Analyst call, p.12"),
        ("user", "Pasted", None, "Your text"),
    ],
)
def test_chip_for_each_source_kind(kind: str, title: str, page: int | None, chip: str) -> None:
    source = PACK.sources["src_rbi_policy_2026_12_04"].model_copy(update={"kind": kind, "title": title})
    assert chip_for(source, page) == chip


def test_chip_shows_an_unparsable_date_as_given() -> None:
    source: Source = PACK.sources["src_rbi_policy_2026_12_04"].model_copy(update={"published_at": "recent"})
    assert chip_for(source, None) == "RBI policy, recent"


# ---------- claims and the summary ----------


def test_to_claim_follows_the_mapping_table() -> None:
    labels = {NIM: "S1", SECTOR: "S3"}
    sup = to_claim(BULL_NIM, "c_05", labels)
    assert (sup.text, sup.original_text, sup.receipts, sup.support_note) == (
        "Margins widened to 3.46%.",
        None,
        ["S1"],
        None,
    )
    rew = to_claim(SECTOR_V, "c_03", labels)
    assert rew.text == "Sector deposits outpaced loans for a third month."
    assert rew.original_text == "Deposits are finally catching up at HDFC Bank."
    assert (rew.receipts, rew.support_note) == (["S3"], "sector-wide, not company-specific")
    gone = to_claim(CUT_V, "c_04", labels)
    assert (gone.support, gone.text, gone.original_text, gone.receipts) == (
        "cut",
        CUT_V.claim.text,
        CUT_V.claim.text,
        [],
    )
    assert gone.support_note == "no source given"
    op = to_claim(OPINION_V, "c_06", labels)
    assert (op.support, op.receipts, op.original_text) == ("opinion", [], None)


def test_support_summary_is_counted_from_claims() -> None:
    assert support_summary(VERIFIED).model_dump() == {
        "total": 6,
        "supported": 3,
        "reworded": 1,
        "opinion": 1,
        "cut": 1,
    }
    assert support_summary([]).total == 0


def test_judge_input_never_contains_cut_claims() -> None:
    claims = [to_claim(v, f"c_{i}", {NIM: "S1", PROFIT: "S2", SECTOR: "S3"}) for i, v in enumerate(VERIFIED)]
    out = judge_input(claims)
    assert {c.support for c in out} == {"supported", "reworded", "opinion"}
    assert all("market share" not in c.text for c in out)
    assert out[2] == JudgeClaim(
        id="c_2", support="reworded", text="Sector deposits outpaced loans for a third month.", receipts=["S3"]
    )


# ---------- the whole document ----------


def test_publish_builds_the_research_document() -> None:
    doc = publish(VERIFIED, [BULL_TURN, BEAR_TURN], PACK)
    assert [c.id for c in doc.findings] == ["c_01", "c_02"]
    assert [c.id for c in doc.claims] == ["c_03", "c_04", "c_05", "c_06"]
    assert doc.claims[1].support == "cut"  # cut claims stay in Research.claims
    assert doc.labels == {NIM: "S1", PROFIT: "S2", SECTOR: "S3"}
    bull, bear = doc.turns
    assert bull.text == "Sector deposits outpaced loans for a third month [S3]. Margins widened to 3.46% [S1]."
    assert (bull.claim_ids, bull.receipts) == (["c_03", "c_04", "c_05"], ["S3", "S1"])
    assert (bear.text, bear.receipts) == ("Funding costs rise first for banks.", [])
    assert doc.support.model_dump() == support_summary([*doc.findings, *doc.claims]).model_dump()
    assert "c_04" not in {c.id for c in doc.judge_input}
    assert doc.audit == {
        "total": 6,
        "supported": 3,
        "reworded": 1,
        "opinion": 1,
        "cut": 1,
        "quote_repairs": 0,
        "downgrades": 0,
    }
    for receipt in doc.receipts:
        assert receipt.passage.quote == receipt.passage.text[receipt.passage.quote_start : receipt.passage.quote_end]


def test_publish_keeps_labels_and_appends_new_receipts_in_a_later_version() -> None:
    v1 = publish(VERIFIED, [BULL_TURN], PACK)
    rbi = supported("k7", "The repo rate went up 50 bps.", RBI, "raise the policy repo rate by 50 basis points")
    v2 = publish([BULL_NIM, SECTOR_V, rbi], [], PACK, previous_labels=v1.labels, mark_new=True)
    assert v2.labels[NIM] == "S1"
    assert v2.labels[SECTOR] == "S3"
    assert v2.labels[RBI] == "S4"
    by_label = {r.label: r for r in v2.receipts}
    assert by_label["S4"].is_new is True
    assert by_label["S1"].is_new is None
    assert "S2" not in by_label  # not cited in this version, but its label stays reserved
    assert v2.labels[PROFIT] == "S2"


# ---------- the Judge's verdict (§5.4) ----------


class JudgeOut(BaseModel):
    text: str
    cited_claim_ids: list[str]


DOC = publish(VERIFIED, [BULL_TURN, BEAR_TURN], PACK)
PUBLISHED: list[Claim] = DOC.findings + DOC.claims


def test_verdict_drops_unknown_and_cut_ids_and_unions_receipts() -> None:
    out = check_verdict(
        JudgeOut(text="Margins widened.", cited_claim_ids=["c_05", "c_03", "c_04", "c_99", "c_05"]), PUBLISHED
    )
    assert out.cited_claim_ids == ["c_05", "c_03"]
    assert out.dropped_ids == ["c_04", "c_99"]
    assert out.receipts == ["S1", "S3"]


def test_stray_number_sentences_are_found_with_allowed_numbers() -> None:
    text = "Margins are at 3.46%. Profit might hit ₹20,000 crore. I say 55 in 100. Weight 4%."
    assert stray_sentences(text, PUBLISHED, allowed_numbers=(55, 4)) == ["Profit might hit ₹20,000 crore."]


def test_settle_judge_retries_once_then_removes_the_stray_sentence() -> None:
    replies = [
        JudgeOut(text="Margins are at 3.46%. Profit will be ₹20,000 crore.", cited_claim_ids=["c_01"]),
        JudgeOut(text="Margins are at 3.46%. Deposits may reach 9%.", cited_claim_ids=["c_01", "c_42"]),
    ]
    calls = 0

    async def run() -> JudgeOut:
        nonlocal calls
        calls += 1
        return replies[calls - 1]

    out, verdict = asyncio.run(settle_judge(run, PUBLISHED))
    assert calls == 2
    assert out is replies[1]
    assert verdict.retried is True
    assert verdict.text == "Margins are at 3.46%."
    assert verdict.removed_sentences == ["Deposits may reach 9%."]
    assert verdict.cited_claim_ids == ["c_01"]
    assert verdict.dropped_ids == ["c_42"]


def test_settle_judge_accepts_a_clean_verdict_first_time() -> None:
    calls = 0

    async def run() -> JudgeOut:
        nonlocal calls
        calls += 1
        return JudgeOut(text="Margins are at 3.46%, and I say 55 in 100.", cited_claim_ids=["c_01"])

    _, verdict = asyncio.run(settle_judge(run, PUBLISHED, allowed_numbers=(55,)))
    assert calls == 1
    assert verdict.retried is False
    assert verdict.removed_sentences == []
    assert verdict.receipts == ["S1"]
