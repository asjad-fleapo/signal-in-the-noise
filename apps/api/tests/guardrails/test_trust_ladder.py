"""Trust ladder: each check, each decision-table row, burst detection on the bundled posts, and the link rules."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from app.feed.evidence import load_preset
from app.guardrails import trust_ladder as tl
from app.guardrails.trust_ladder import Claim, Evidence, Headline, Page, Post

T0 = datetime.fromisoformat("2026-12-09T15:00:00+05:30")
RBI_URL = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=64116"
RBI_PAGE = "the MPC voted to increase the policy repo rate by 50 bps to 6.00 per cent"


def claim(text: str, **kw: Any) -> Claim:
    return Claim(text=text, received_at=T0, **kw)


def posts(
    n: int, text: str = "same words posted again and again by many", *, spacing_s: int = 10, age: int = 400
) -> tuple[Post, ...]:
    return tuple(
        Post(account=f"a{i}", text=text, at=T0 + timedelta(seconds=i * spacing_s), account_age_days=age)
        for i in range(n)
    )


def outlet(title: str, publisher: str) -> Headline:
    return Headline(title=title, publisher=publisher, published_at=T0)


# ---------- helpers ----------


def test_key_numbers_ignore_words_like_q2_and_fy27() -> None:
    assert tl.key_numbers("Repo up 50 bps to 6.00%, ₹12,000 cr, Q2 FY27") == {50.0, 6.0, 12000.0}


def test_content_words_drop_stopwords_and_single_letters() -> None:
    assert tl.content_words("The RBI is a bank of India") == {"rbi", "bank", "india"}


def test_jaccard_of_empty_sets_is_zero() -> None:
    assert tl.jaccard(set(), set()) == 0.0
    assert tl.jaccard({"a"}, {"a", "b"}) == 0.5


def test_shingles_short_text_is_one_shingle_and_empty_is_empty() -> None:
    assert tl.shingles("two words") == frozenset({("two", "words")})
    assert tl.shingles("") == frozenset()
    assert len(tl.shingles("one two three four five six")) == 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Reliance chairman arrested in fraud", "severe"),
        ("RBI hikes repo rate", "policy"),
        ("HDFC Bank announces dividend", "corporate"),
        ("Markets were quiet", "other"),
    ],
)
def test_claim_class(text: str, expected: str) -> None:
    assert tl.claim_class(text) == expected


def test_official_domains_include_exchanges_regulators_and_company_sites() -> None:
    for domain in ("rbi.org.in", "nseindia.com", "nseindia.in", "bseindia.com", "sebi.gov.in", "ril.com"):
        assert domain in tl.OFFICIAL_DOMAINS
    assert "example.com" not in tl.OFFICIAL_DOMAINS


@pytest.mark.parametrize(
    ("url", "official"),
    [
        ("https://www.rbi.org.in/x", True),
        ("https://nsearchives.nseindia.com/a.pdf", True),
        ("https://rbi.org.in.example.com/x", False),
        ("https://rbi-org.in/x", False),
        ("ftp://rbi.org.in/x", False),
    ],
)
def test_is_official_url_matches_registrable_domain_only(url: str, official: bool) -> None:
    assert tl.is_official_url(url) is official


def test_mirror_hosts_count_as_official() -> None:
    assert tl.is_official_url("https://feed.organiser.dev/a", ["feed.organiser.dev"])
    assert tl.is_official_url("https://news.organiser.dev/a", ["organiser.dev"])
    assert not tl.is_official_url("https://feed.organiser.dev/a", [" "])


# ---------- check 1: official source ----------


def test_official_link_with_matching_page_passes() -> None:
    ev = Evidence(page=Page(url=RBI_URL, status=200, text=RBI_PAGE))
    out = tl.check_official_source(claim("RBI raises repo rate by 50 bps to 6.00%", url=RBI_URL), ev)
    assert (out.ok, out.domain, out.mirror) == (True, "rbi.org.in", False)


def test_link_whose_text_claims_rbi_but_goes_elsewhere_fails_and_names_the_real_domain() -> None:
    url = "https://rbi.org.in.example.com/press"
    out = tl.check_official_source(claim("rbi.org.in says repo up 50 bps to 6.00%", url=url), Evidence())
    assert out.ok is False
    assert "example.com" in out.text
    assert "not an official site" in out.text


def test_official_link_that_redirected_elsewhere_fails_on_the_final_domain() -> None:
    ev = Evidence(page=Page(url="https://evil.example.net/x", status=200, text=RBI_PAGE))
    out = tl.check_official_source(claim("repo up 50 bps to 6.00%", url=RBI_URL), ev)
    assert out.ok is False
    assert out.domain == "example.net"


def test_official_link_we_could_not_open_is_unknown() -> None:
    out = tl.check_official_source(claim("repo up", url=RBI_URL), Evidence(page_error="timeout"))
    assert out.ok is None
    assert out.text == "Could not open the link"
    not_ok = Evidence(page=Page(url=RBI_URL, status=404, text=""))
    assert tl.check_official_source(claim("repo up", url=RBI_URL), not_ok).ok is None


def test_official_page_that_does_not_say_it_fails() -> None:
    ev = Evidence(page=Page(url=RBI_URL, status=200, text=RBI_PAGE))
    out = tl.check_official_source(claim("RBI cuts repo rate by 25 bps to 5.25%", url=RBI_URL), ev)
    assert out.ok is False
    assert "does not say this" in out.text


def test_mirror_host_passes_and_is_flagged() -> None:
    url = "https://feed.organiser.dev/rbi"
    ev = Evidence(page=Page(url=url, status=200, text=RBI_PAGE))
    out = tl.check_official_source(claim("repo rate up 50 bps to 6.00%", url=url), ev, ["feed.organiser.dev"])
    assert out.ok
    assert out.mirror


def test_no_link_searches_official_feed_entries() -> None:
    entry = Headline(
        title="RBI raises repo rate by 50 bps to 6.00 per cent",
        publisher="Reserve Bank of India",
        url=RBI_URL,
        published_at=T0 - timedelta(hours=3),
    )
    out = tl.check_official_source(claim("RBI hikes repo rate by 50 bps to 6.00%"), Evidence(official_entries=(entry,)))
    assert out.ok
    assert out.domain == "rbi.org.in"
    assert out.text.startswith("Reserve Bank of India")


def test_old_official_entry_does_not_count_and_policy_claims_show_the_line() -> None:
    entry = Headline(
        title="RBI raises repo rate by 50 bps to 6.00", publisher="", url=None, published_at=T0 - timedelta(days=5)
    )
    out = tl.check_official_source(claim("RBI hikes repo rate by 50 bps to 6.00%"), Evidence(official_entries=(entry,)))
    assert out.ok is False
    assert out.shown


def test_no_link_company_claim_hides_the_official_line() -> None:
    out = tl.check_official_source(claim("Reliance Industries chairman arrested"), Evidence())
    assert out.ok is False
    assert not out.shown


def test_saved_copies_measure_time_from_when_they_were_taken() -> None:
    entry = Headline(title="RBI raises repo rate by 50 bps to 6.00", published_at=T0 - timedelta(days=5))
    ev = Evidence(official_entries=(entry,), as_of=T0 - timedelta(days=5))
    assert tl.check_official_source(claim("RBI hikes repo rate by 50 bps to 6.00%"), ev).ok


def test_zone_less_times_are_read_as_ist() -> None:
    entry = Headline(
        title="RBI raises repo rate by 50 bps to 6.00", published_at=datetime.fromisoformat("2026-12-09T12:00:00")
    )
    assert tl.check_official_source(
        claim("RBI hikes repo rate by 50 bps to 6.00%"), Evidence(official_entries=(entry,))
    ).ok


# ---------- check 2: exchange filing ----------


def test_filing_by_the_named_company_on_the_same_subject_passes() -> None:
    filing = Headline(title="HDFC Bank Q2 FY27 results with press release", issuer="HDFCBANK", published_at=T0)
    out = tl.check_exchange_filing(
        claim("HDFC Bank Q2 FY27 results", tickers=("HDFCBANK",)), Evidence(filings=(filing,))
    )
    assert out.ok
    assert "HDFC Bank" in out.text


def test_company_name_alone_is_not_a_match() -> None:
    filing = Headline(title="HDFC Bank Q2 FY27 results with press release", issuer="HDFCBANK", published_at=T0)
    out = tl.check_exchange_filing(
        claim("HDFC Bank to announce special dividend", tickers=("HDFCBANK",)), Evidence(filings=(filing,))
    )
    assert out.ok is False
    assert out.text == "No exchange filing from HDFC Bank"


def test_filing_from_another_company_or_too_old_does_not_count() -> None:
    other = Headline(title="special dividend declared record date", issuer="TCS", published_at=T0)
    old = Headline(
        title="special dividend declared record date", issuer="HDFCBANK", published_at=T0 - timedelta(days=9)
    )
    c = claim("HDFC Bank special dividend declared", tickers=("HDFCBANK",))
    assert tl.check_exchange_filing(c, Evidence(filings=(other, old))).ok is False


def test_no_tickers_means_the_filing_check_does_not_apply() -> None:
    out = tl.check_exchange_filing(claim("RBI hikes repo rate"), Evidence())
    assert out.ok is None
    assert not out.shown


def test_unknown_ticker_falls_back_to_the_ticker_itself() -> None:
    out = tl.check_exchange_filing(claim("ZZZ results", tickers=("ZZZ",)), Evidence())
    assert out.text == "No exchange filing from ZZZ"


# ---------- check 3: outlets ----------


def test_two_trusted_groups_pass_and_sister_titles_count_once() -> None:
    heads = (
        outlet("RBI hikes repo rate by 50 bps to 6%", "The Economic Times"),
        outlet("RBI hikes repo rate 50 bps to 6% in surprise", "Times of India"),  # same group as ET
        outlet("RBI raises repo rate by 50 bps to 6 per cent", "Mint"),
    )
    out = tl.check_trusted_outlets(claim("RBI hikes repo rate by 50 bps to 6%"), Evidence(headlines=heads))
    assert out.ok
    assert out.count == 2


def test_untrusted_unrelated_and_wrong_number_headlines_do_not_count() -> None:
    heads = (
        outlet("RBI hikes repo rate by 50 bps to 6%", "Random Blog"),
        outlet("Gold prices rise again", "Mint"),
        outlet("RBI hikes repo rate by 25 bps to 5.75%", "Reuters"),
    )
    out = tl.check_trusted_outlets(claim("RBI hikes repo rate by 50 bps to 6%"), Evidence(headlines=heads))
    assert (out.ok, out.count, out.text) == (False, 0, "0 trusted outlets report this")


def test_syndicated_copies_collapse_to_one() -> None:
    title = "RBI hikes repo rate by 50 bps to 6% as inflation stays high"
    heads = (outlet(title, "Reuters"), outlet(title, "Business Standard"))
    out = tl.check_trusted_outlets(claim("RBI hikes repo rate by 50 bps to 6%"), Evidence(headlines=heads))
    assert out.count == 1
    assert out.text == "Only 1 trusted outlet reports it"


# ---------- check 4: coordination ----------


def test_burst_on_the_bundled_fake_fraud_posts() -> None:
    preset = load_preset("fake_fraud")
    assert preset.evidence.posts is not None
    burst = tl.find_burst(preset.evidence.posts)
    assert burst is not None
    assert (burst.accounts, burst.window_minutes) == (140, 9)
    assert sum(burst.per_minute) == 140
    assert len(burst.per_minute) == 9


def test_fewer_than_20_identical_posts_is_not_a_burst() -> None:
    assert tl.find_burst(posts(19)) is None
    assert tl.find_burst(()) is None


def test_identical_posts_spread_over_hours_are_not_a_burst() -> None:
    assert tl.find_burst(posts(40, spacing_s=120)) is None


def test_varied_posts_do_not_cluster() -> None:
    varied = tuple(
        Post(
            account=f"a{i}",
            text=f"post number {i} talks about topic {i * 7} in its own words",
            at=T0,
            account_age_days=400,
        )
        for i in range(30)
    )
    assert tl.find_burst(varied) is None
    assert tl.check_coordination(Evidence(posts=varied)).ok is True


def test_coordination_without_posts_is_unknown() -> None:
    out = tl.check_coordination(Evidence())
    assert out.ok is None
    assert out.text == "No posting data to check"


def test_mostly_young_accounts_are_coordinated() -> None:
    young = tuple(
        Post(
            account=f"n{i}",
            text=f"unique words {i} here and {i * 3} there",
            at=T0 + timedelta(minutes=i),
            account_age_days=3,
        )
        for i in range(25)
    )
    out = tl.check_coordination(Evidence(posts=young))
    assert out.ok is False
    assert out.text == "25 posts from accounts under 30 days old"
    assert out.burst is None


# ---------- check 5: hype ----------


def test_hype_score_counts_each_pattern_and_emoji_kind_once() -> None:
    score, phrases = tl.hype_score("TCS will 3x, guaranteed! 🚀🚀🚀 💰")
    assert score == 4
    assert phrases == ("3x", "guaranteed", "🚀", "💰")


def test_shouting_counts_but_short_acronyms_do_not() -> None:
    assert tl.hype_score("BUY THIS STOCK NOW BEFORE MONDAY")[1] == ("ALL CAPS",)
    assert tl.hype_score("RBI MPC")[0] == 0


def test_hype_line_is_shown_only_when_it_fires() -> None:
    assert tl.check_hype_words(claim("Quiet results")).shown is False
    out = tl.check_hype_words(claim("TCS will 3x by March 🚀🚀"))
    assert out.ok is False
    assert out.text == "Hype words: '3x', 🚀"


# ---------- the decision table, one test per row ----------


def test_row_1_official_source_verifies() -> None:
    preset = load_preset("rate_hike")
    result = tl.assess(claim(preset.title, url=preset.url), preset.evidence)
    assert (result.trust, result.row) == ("verified", 1)
    assert result.trust_reason == "Matched to the official source (rbi.org.in)."
    assert result.saved is True


def test_row_1_mirror_says_so() -> None:
    url = "https://feed.organiser.dev/rbi"
    ev = Evidence(page=Page(url=url, status=200, text=RBI_PAGE))
    result = tl.assess(claim("repo rate up 50 bps to 6.00%", url=url), ev, mirror_hosts=["feed.organiser.dev"])
    assert result.trust_reason == "Matched to the event's official feed (organiser.dev)."


def test_row_2_exchange_filing_verifies() -> None:
    filing = Headline(title="Board approves special dividend record date", issuer="HDFCBANK", published_at=T0)
    result = tl.assess(
        claim("HDFC Bank board approves special dividend", tickers=("HDFCBANK",)), Evidence(filings=(filing,))
    )
    assert (result.trust, result.row) == ("verified", 2)


def test_row_3_two_outlets_verify() -> None:
    heads = (
        outlet("Infosys wins large deal from Europe bank", "Reuters"),
        outlet("Infosys wins large deal Europe bank", "Mint"),
    )
    result = tl.assess(claim("Infosys wins large deal from Europe bank"), Evidence(headlines=heads))
    assert (result.trust, result.row) == ("verified", 3)
    assert result.trust_reason == "2 trusted news outlets report it independently."


def test_row_3_does_not_apply_to_hype() -> None:
    heads = (outlet("Infosys will 3x guaranteed", "Reuters"), outlet("Infosys will 3x guaranteed say", "Mint"))
    result = tl.assess(claim("Infosys will 3x guaranteed"), Evidence(headlines=heads))
    assert (result.trust, result.row) == ("rejected", 5)


def test_row_4_burst_rejects_with_three_reasons_for_the_fake_fraud_sample() -> None:
    preset = load_preset("fake_fraud")
    result = tl.assess(claim(preset.title, tickers=("RELIANCE",), origin="social"), preset.evidence)
    assert (result.trust, result.row) == ("rejected", 4)
    assert result.trust_reason == "140 accounts posted the same text within 9 minutes. That is a campaign, not news."
    assert [(r.ok, r.text) for r in result.reasons] == [
        (False, "No exchange filing from Reliance Industries"),
        (False, "0 trusted outlets report this"),
        (False, "140 accounts posted identical text within 9 minutes"),
    ]
    assert result.burst is not None
    assert sum(result.burst.per_minute) == 140


def test_row_4_young_accounts_reject() -> None:
    young = tuple(
        Post(account=f"n{i}", text=f"buy {i} now please {i * 5}", at=T0 + timedelta(minutes=i), account_age_days=2)
        for i in range(30)
    )
    result = tl.assess(claim("Some stock news"), Evidence(posts=young))
    assert result.row == 4
    assert result.trust_reason.startswith("30 posts came from accounts under 30 days old.")


def test_row_5_hype_rejects() -> None:
    result = tl.assess(claim("TCS will 3x by March 🚀🚀", tickers=("TCS",)), Evidence())
    assert (result.trust, result.row) == ("rejected", 5)
    assert result.trust_reason == "Promises like '3x' are a sales pitch. No source backs it."


def test_row_6_severe_claim_with_no_outlets_rejects() -> None:
    result = tl.assess(claim("Reliance Industries chairman arrested in fraud", tickers=("RELIANCE",)), Evidence())
    assert (result.trust, result.row) == ("rejected", 6)
    assert result.trust_reason == tl.SEVERE_REASON


def test_row_6_waits_for_breaking_news() -> None:
    result = tl.assess(claim("Reliance Industries chairman arrested", tickers=("RELIANCE",), breaking=True), Evidence())
    assert (result.trust, result.row) == ("unverified", 7)


def test_row_7_anything_else_is_held() -> None:
    result = tl.assess(claim("HDFC Bank to announce special dividend", tickers=("HDFCBANK",)), Evidence())
    assert (result.trust, result.row) == ("unverified", 7)
    assert result.trust_reason == tl.UNVERIFIED_REASON


def test_reasons_follow_ladder_order_and_checks_carry_all_five() -> None:
    result = tl.assess(claim("TCS will 3x by March 🚀🚀", tickers=("TCS",)), Evidence(posts=posts(3)))
    assert [c.key for c in result.checks] == list(tl.LADDER_ORDER)
    shown = [c.text for c in result.checks if c.shown]
    assert [r.text for r in result.reasons] == shown


@pytest.mark.parametrize(
    "text",
    ["RBI hikes repo rate", "Markets were quiet today", "Reliance Industries fraud", "TCS 3x 🚀🚀", "Infosys results"],
)
def test_every_outcome_has_at_least_one_reason_line(text: str) -> None:
    result = tl.assess(claim(text), Evidence())
    assert result.reasons
    assert result.trust_reason
