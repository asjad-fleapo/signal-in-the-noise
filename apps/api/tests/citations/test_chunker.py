"""app/citations/chunker.py: passages and their ids (citations.md §2)."""

from __future__ import annotations

import pytest

from app.citations.chunker import MAX_CHARS, Chunk, chunk, is_table_row, keep, pack, passage_id, split_sentences

SRC = "src_hdfcbank_q2fy27"


def texts(chunks: list[Chunk]) -> list[str]:
    return [c.text for c in chunks]


def test_passage_id_format() -> None:
    assert passage_id(SRC, 4, 2) == "src_hdfcbank_q2fy27:p4:c2"


def test_never_splits_inside_a_decimal() -> None:
    sentences = split_sentences("Net interest margin was 3.46% in Q2, up from 3.40%. Deposits grew 15.2% to 27.1 lakh.")
    assert sentences == ["Net interest margin was 3.46% in Q2, up from 3.40%.", "Deposits grew 15.2% to 27.1 lakh."]


def test_splits_on_hindi_danda() -> None:
    assert split_sentences("रेपो दर 6.00% हुई। अगली बैठक फरवरी में होगी।") == ["रेपो दर 6.00% हुई।", "अगली बैठक फरवरी में होगी।"]


def test_does_not_split_after_abbreviations() -> None:
    text = "Profit was Rs. 18,627 crore. Dr. Reddy's said so. The year ended."
    assert split_sentences(text) == ["Profit was Rs. 18,627 crore.", "Dr. Reddy's said so.", "The year ended."]


def test_does_not_split_before_lower_case() -> None:
    assert split_sentences("It rose 2 p.c. in the quarter. Then it fell.") == [
        "It rose 2 p.c. in the quarter.",
        "Then it fell.",
    ]


def test_table_row_detection() -> None:
    assert is_table_row("Net profit 18,627 17,400 16,821")
    assert not is_table_row("Net profit rose 7% in Q2")
    assert not is_table_row("Profit rose 7% to 18,627 crore from 17,400 crore in Q2 FY27.")  # prose with numbers
    assert not is_table_row("Notes " + "about the quarter and its many moving parts " * 3 + "1 2 3")  # mostly words


def test_table_rows_stay_with_their_header() -> None:
    page = (
        "Results summary\nNet profit 18,627 17,400 16,821\nNII 31,550 30,110 28,470\n\n"
        "After the table comes a paragraph of prose."
    )
    out = chunk([page], SRC, paged=True)
    assert out[0].text == "Results summary\nNet profit 18,627 17,400 16,821\nNII 31,550 30,110 28,470"
    assert out[1].text == "After the table comes a paragraph of prose."


def test_prose_before_a_table_is_its_own_chunk() -> None:
    page = "The bank grew its book well in the quarter.\nKey numbers\nNet profit 18,627 17,400 16,821"
    out = texts(chunk([page], SRC, paged=False))
    assert out == ["The bank grew its book well in the quarter.", "Key numbers\nNet profit 18,627 17,400 16,821"]


def test_long_table_repeats_header_and_respects_limit() -> None:
    rows = [f"Line {i} {1000 + i} {2000 + i} {3000 + i} {4000 + i}" for i in range(40)]
    out = chunk(["Header row\n" + "\n".join(rows)], SRC, paged=True)
    assert len(out) > 1
    assert all(c.text.startswith("Header row\n") for c in out)
    assert all(len(c.text) <= MAX_CHARS for c in out)
    body = [line for c in out for line in c.text.split("\n")[1:]]
    assert body == rows  # every row once, in order


def test_chunks_respect_the_limit_and_do_not_overlap() -> None:
    sentences = [f"Sentence number {i} says the deposit base grew in a steady way." for i in range(30)]
    out = chunk([" ".join(sentences)], SRC, paged=False)
    assert len(out) > 1
    assert all(len(c.text) <= MAX_CHARS for c in out)
    assert " ".join(c.text for c in out) == " ".join(sentences)


def test_a_quote_lives_in_exactly_one_chunk() -> None:
    sentences = [f"Filler sentence {i} keeps the page long enough to need chunks." for i in range(20)]
    quote = "Net interest margin was 3.46% in Q2 FY27."
    sentences.insert(9, quote)
    out = chunk([" ".join(sentences)], SRC, paged=True)
    assert sum(quote in c.text for c in out) == 1


def test_a_single_long_sentence_is_its_own_chunk() -> None:
    long_sentence = "The bank " + "steadily " * 100 + "grew."
    out = chunk(
        [f"An opener sentence that gives the context here. {long_sentence} A closing sentence follows it in the text."],
        SRC,
        paged=True,
    )
    assert texts(out) == [
        "An opener sentence that gives the context here.",
        long_sentence,
        "A closing sentence follows it in the text.",
    ]
    assert len(out[1].text) > MAX_CHARS


def test_drops_short_fragments_without_numbers() -> None:
    assert keep("Q2: 3.46%")
    assert not keep("Thank you.")
    assert texts(chunk(["Thank you.\n\nRepo 6.00%"], SRC, paged=False)) == ["Repo 6.00%"]


def test_pdf_page_numbers_survive() -> None:
    pages = ["Page one talks about the deposit franchise in detail.", "", "Page three reports a margin of 3.46%."]
    out = chunk(pages, SRC, paged=True)
    assert [(c.id, c.page) for c in out] == [(f"{SRC}:p1:c1", 1), (f"{SRC}:p3:c1", 3)]


def test_unpaged_documents_use_page_zero_and_keep_counting() -> None:
    out = chunk(
        ["First paragraph says something rather useful.", "Second page of an RSS item, also useful."], SRC, paged=False
    )
    assert [c.id for c in out] == [f"{SRC}:p0:c1", f"{SRC}:p0:c2"]
    assert {c.page for c in out} == {0}


@pytest.mark.parametrize("units", [[], ["one"]])
def test_pack_edges(units: list[str]) -> None:
    assert pack(units) == units


def test_empty_document() -> None:
    assert chunk([], SRC, paged=True) == []
    assert chunk(["   \n\n  "], SRC, paged=True) == []
