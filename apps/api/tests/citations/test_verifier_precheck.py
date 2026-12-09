"""Pre-check (citations.md §4.A): ids, exact quotes with repair, numbers, entity scope and dates. No LLM."""

from __future__ import annotations

import pytest

from app.citations.verifier import (
    ClaimAgent,
    ClaimIn,
    Figure,
    Flag,
    Note,
    Pack,
    PackPassage,
    RawClaim,
    extract_figures,
    figure_supported,
    locate,
    normalise,
    period_tokens,
    precheck,
    repair_quote,
    sentence_spans,
    unsupported_figures,
)
from tests.fixtures.citations import BLOG, NIM, PROFIT, RBI, SECTOR, load_pack

PACK = load_pack()


def fact(text: str, ids: list[str], quote: str | None = None, agent: ClaimAgent = "bull") -> ClaimIn:
    return ClaimIn("k1", agent, RawClaim(text=text, kind="fact", passage_ids=ids, quote=quote))


# ---------- numbers: table-driven ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NIM was 3.40%", [Figure(3.4, "pct", 0.005)]),
        ("NIM was 3.4 per cent", [Figure(3.4, "pct", 0.05)]),
        ("up 6 bps", [Figure(0.06, "pct", 0.005)]),
        ("up 6 basis points", [Figure(0.06, "pct", 0.005)]),
        ("a 0.06 percentage point rise", [Figure(0.06, "pct", 0.005)]),
        ("₹16,821 crore", [Figure(16821e7, "inr", 0.5e7)]),
        ("Rs. 12 cr", [Figure(12e7, "inr", 0.5e7)]),
        ("₹4.5 lakh", [Figure(4.5e5, "inr", 0.05e5)]),
        ("₹1.2 lakh crore", [Figure(1.2e12, "inr", 0.05e12)]),
        ("₹500", [Figure(500, "inr", 0.5)]),
        ("7 branches", [Figure(7, "plain", 0.5)]),
        ("₹2010 crore", [Figure(2010e7, "inr", 0.5e7)]),
    ],
)
def test_extract_figures_normalises_units(text: str, expected: list[Figure]) -> None:
    got = extract_figures(text)
    assert [(f.unit, f.tolerance) for f in got] == [(f.unit, f.tolerance) for f in expected]
    assert [f.value for f in got] == pytest.approx([f.value for f in expected])


@pytest.mark.parametrize(
    "text",
    [
        "In Q2 FY27 and FY2027",
        "The NIFTY 50 and SENSEX moved",
        "On 8 Dec 2026",
        "H1 results and 4G rollout",
        "See [p:src_hdfcbank_q2fy27:p4:c2] and [S1]",
    ],
)
def test_extract_figures_ignores_dates_indexes_and_markers(text: str) -> None:
    assert extract_figures(text) == []


POOL = extract_figures(
    "NIM was 3.46% against 3.40%. Profit ₹16,821 crore vs ₹15,976 crore. Repo up 50 basis points to 6.00 per cent."
)


@pytest.mark.parametrize(
    ("claim", "ok"),
    [
        ("3.4%", True),  # 3.40% equals 3.4
        ("3.46%", True),
        ("6 bps", True),  # difference 3.46 - 3.40, in basis points
        ("0.06 percentage points", True),
        ("7 bps", False),
        ("5.3%", True),  # change: 16,821 / 15,976 - 1
        ("105.3%", True),  # ratio: 16,821 / 15,976
        ("₹16,821 crore", True),
        ("₹16,820 crore", False),
        ("50 bps", True),
        ("6%", True),
        ("3.5%", False),
        ("12%", False),
    ],
)
def test_figure_supported_directly_or_by_one_operation(claim: str, ok: bool) -> None:
    (figure,) = extract_figures(claim)
    assert figure_supported(figure, POOL) is ok


def test_unsupported_figures_lists_only_the_missing_ones() -> None:
    passages = [PACK.passages[NIM]]
    assert unsupported_figures("NIM rose from 3.40% to 3.46%, up 6 bps.", passages) == []
    assert [f.value for f in unsupported_figures("NIM rose to 3.5%, up 6 bps.", passages)] == [3.5]


# ---------- dates ----------


@pytest.mark.parametrize(
    ("text", "tokens"),
    [
        ("In Q2 FY27 margins rose", ["Q2FY27"]),
        ("In Q2 FY 2027", ["Q2FY27"]),
        ("For FY'27", ["FY27"]),
        ("H1 FY27 and Q3", ["H1FY27", "Q3"]),
        ("Since 2026", ["2026"]),
        ("₹2010 crore", []),
        ("No period here", []),
    ],
)
def test_period_tokens(text: str, tokens: list[str]) -> None:
    assert period_tokens(text) == tokens


# ---------- text helpers ----------


def test_normalise_and_locate_map_back_to_original_offsets() -> None:
    text = "Net  interest\nmargin​ was 3.46%."
    assert normalise(text) == "Net interest margin was 3.46%."
    span = locate("interest margin was 3.46%", text)
    assert span is not None
    assert text[span[0] : span[1]] == "interest\nmargin​ was 3.46%"
    assert locate("margin was 3.47%", text) is None
    assert locate("   ", text) is None


def test_sentence_spans_never_split_inside_a_number() -> None:
    text = "  NIM was 3.46%. It rose.  Then 3.40% fell! "
    assert [text[a:b] for a, b in sentence_spans(text)] == ["NIM was 3.46%.", "It rose.", "Then 3.40% fell!"]
    assert sentence_spans("   ") == []


def test_repair_picks_the_longest_sentence_sharing_most_tokens() -> None:
    passage = PACK.passages[NIM]
    fixed = repair_quote("net interest margin was 3.46% in Q2", [passage])
    assert fixed is not None
    pid, (start, end) = fixed
    assert pid == NIM
    assert passage.text[start:end] == "Net interest margin was 3.46% in Q2 FY27, against 3.40% in Q1 FY27."
    assert repair_quote("loan book doubled overnight", [passage]) is None
    assert repair_quote("...", [passage]) is None


# ---------- A.1 ids ----------


@pytest.mark.parametrize(
    "ids",
    [[], ["src_unknown:p1:c1"], [BLOG]],
    ids=["no passage", "id not in pack", "non-verified source"],
)
def test_fact_without_a_citable_passage_is_cut(ids: list[str]) -> None:
    pre = precheck(fact("HDFC Bank will double in a month.", ids, "HDFC Bank will double"), PACK)
    assert pre.decided is not None
    assert pre.decided.support == "cut"
    assert pre.decided.note == Note.NO_SOURCE
    assert pre.decided.original_text == "HDFC Bank will double in a month."


def test_unknown_ids_are_dropped_and_known_ones_kept() -> None:
    pre = precheck(fact("NIM was 3.46%.", ["nope:p0:c1", NIM, NIM, BLOG], "Net interest margin was 3.46%"), PACK)
    assert pre.passage_ids == (NIM,)
    assert pre.decided is None


def test_pack_citable_needs_a_known_verified_source() -> None:
    orphan = Pack.build([PackPassage(id="x:p0:c1", source_id="missing", text="t")], [])
    assert orphan.citable("x:p0:c1") is None
    assert PACK.citable(RBI) is not None


# ---------- A.2 quote ----------


def test_exact_quote_is_located() -> None:
    pre = precheck(fact("HDFC Bank NIM was 3.46% in Q2 FY27.", [NIM], "margin was 3.46% in Q2 FY27"), PACK)
    assert pre.flags == frozenset()
    assert pre.passage_id == NIM
    assert pre.span is not None
    assert PACK.passages[NIM].text[pre.span[0] : pre.span[1]] == "margin was 3.46% in Q2 FY27"
    assert pre.repaired is False


def test_inexact_quote_is_repaired_from_the_passage() -> None:
    pre = precheck(fact("Profit was ₹16,821 crore.", [PROFIT], "net profit was ₹16,821 crore this quarter"), PACK)
    assert pre.repaired is True
    assert pre.passage_id == PROFIT
    assert pre.span is not None
    quote = PACK.passages[PROFIT].text[pre.span[0] : pre.span[1]]
    assert quote.startswith("Net profit for the quarter was ₹16,821 crore")


def test_missing_quote_is_repaired_from_the_claim_text() -> None:
    pre = precheck(fact("Gross NPA stood at 1.42%.", [PROFIT]), PACK)
    assert pre.repaired is True
    assert Flag.QUOTE_MISSING not in pre.flags


def test_unrepairable_quote_is_flagged_for_the_verifier() -> None:
    pre = precheck(fact("Loans doubled.", [PROFIT], "loan book doubled overnight"), PACK)
    assert Flag.QUOTE_MISSING in pre.flags
    assert pre.span is None
    assert pre.decided is None


# ---------- A.3 to A.5 ----------


def test_nim_claim_with_derived_bps_passes_the_number_check() -> None:
    claim = fact("NIM 3.40% → 3.46%, up 6 bps.", [NIM], "Net interest margin was 3.46% in Q2 FY27, against 3.40%")
    assert precheck(claim, PACK).flags == frozenset()


def test_number_not_in_the_passage_is_flagged() -> None:
    claim = fact("NIM rose to 3.6%.", [NIM], "Net interest margin was 3.46%")
    assert Flag.NUMBER_MISMATCH in precheck(claim, PACK).flags


def test_sector_wide_passage_for_a_company_claim_is_entity_scope() -> None:
    claim = fact(
        "Deposits are finally catching up at HDFC Bank.",
        [SECTOR],
        "Deposit growth at private banks outpaced loan growth",
    )
    assert precheck(claim, PACK).flags == frozenset({Flag.ENTITY_SCOPE})


def test_company_named_in_the_source_title_is_in_scope() -> None:
    claim = fact("HDFC Bank's gross NPA was 1.42%.", [PROFIT], "Gross NPA stood at 1.42%")
    assert Flag.ENTITY_SCOPE not in precheck(claim, PACK).flags


def test_period_missing_from_passage_and_metadata_is_flagged() -> None:
    ok = fact("In Q2 FY27 NIM was 3.46%.", [NIM], "Net interest margin was 3.46%")
    wrong = fact("In Q3 FY27 NIM was 3.46%.", [NIM], "Net interest margin was 3.46%")
    from_metadata = fact("In 2026 the repo rate rose 50 bps.", [RBI], "raise the policy repo rate by 50 basis points")
    assert Flag.DATE_MISMATCH not in precheck(ok, PACK).flags
    assert Flag.DATE_MISMATCH in precheck(wrong, PACK).flags
    assert Flag.DATE_MISMATCH not in precheck(from_metadata, PACK).flags


def test_opinions_skip_the_checks_but_keep_citable_ids() -> None:
    item = ClaimIn(
        "k9", "bear", RawClaim(text="Funding costs rise first for banks.", kind="opinion", passage_ids=[RBI])
    )
    pre = precheck(item, PACK)
    assert pre.decided is None
    assert pre.flags == frozenset()
    assert pre.passage_ids == (RBI,)


def test_pack_without_entity_names_skips_the_entity_check() -> None:
    bare = Pack(PACK.passages, PACK.sources)
    claim = fact("Deposits are catching up at HDFC Bank.", [SECTOR], "Deposit growth at private banks")
    assert Flag.ENTITY_SCOPE not in precheck(claim, bare).flags
