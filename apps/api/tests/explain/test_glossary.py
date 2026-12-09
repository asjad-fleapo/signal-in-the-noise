"""The static glossary: required entries, both languages, selection order and the copy-rules audit."""

from __future__ import annotations

import pytest

from app.domain.models import GlossaryEntry, Lang
from app.explain import glossary
from app.guardrails.copy_rules import audit_static

REQUIRED = ("nim", "npa", "beat_nifty", "repo_rate", "basis_point", "drawdown", "paper_trade", "calibration", "band")


def test_required_terms_exist_in_both_languages() -> None:
    for key in REQUIRED:
        term = glossary.BY_KEY[key]
        assert term.term["en"]
        assert term.term["hi"]
        assert term.meaning["en"]
        assert term.meaning["hi"]
    assert len(glossary.TERMS) >= 25
    assert len(glossary.KEYS) == len(set(glossary.KEYS))


def test_hindi_meanings_are_devanagari() -> None:
    assert all(any("ऀ" <= ch <= "ॿ" for ch in t.meaning["hi"]) for t in glossary.TERMS)


def test_static_text_passes_the_copy_rules() -> None:
    assert audit_static(glossary.all_strings()) == {}


def test_select_orders_by_first_appearance_and_caps_at_four() -> None:
    text = "Deposits grew. The net interest margin rose and bad loans fell. The repo rate held. Its index rose."
    assert glossary.select([], text) == ["deposits", "nim", "npa", "repo_rate"]


def test_select_puts_named_but_absent_keys_last_and_drops_unknown_names() -> None:
    text = "Bad loans fell."
    assert glossary.select(["volatility", "made_up", "npa"], text) == ["npa", "volatility"]


def test_margin_does_not_double_count_net_interest_margin() -> None:
    assert glossary.select([], "The net interest margin rose.") == ["nim"]


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_entries_and_keys_round_trip(lang: Lang) -> None:
    rows = glossary.entries(["npa", "band"], lang)
    assert [r.term for r in rows] == [glossary.BY_KEY["npa"].term[lang], glossary.BY_KEY["band"].term[lang]]
    assert glossary.keys_for(rows, lang) == ["npa", "band"]


def test_keys_for_skips_rows_not_in_the_table() -> None:
    assert glossary.keys_for([GlossaryEntry(term="Made up", meaning="x")], "en") == []
