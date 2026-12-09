"""Speech normalisation table tests (explain-i18n-voice.md §6) and the speech-text builder."""

from __future__ import annotations

import re

import pytest

from app.domain.models import Lang
from app.explain import speech
from app.guardrails.copy_rules import audit_static

SPLIT = re.compile(r"(?<=[.?!।])\s+")


@pytest.mark.parametrize(
    ("text", "lang", "spoken"),
    [
        ("₹10,01,240", "en", "10 lakh 1 thousand 240 rupees"),
        ("₹10,01,240", "hi", "10 लाख 1 हज़ार 240 रुपये"),
        ("₹186", "en", "186 rupees"),
        ("₹186", "hi", "186 रुपये"),
        ("₹2,50,00,000", "en", "2 crore 50 lakh rupees"),
        ("₹3,573.62 crore", "en", "3 thousand 573.62 crore rupees"),
        ("₹3,573.62 करोड़", "hi", "3 हज़ार 573.62 करोड़ रुपये"),
        ("₹5 lakh", "hi", "5 लाख रुपये"),
        ("₹0.5", "en", "0.5 rupees"),
        ("3.46%", "en", "3.46 percent"),
        ("3.46%", "hi", "3.46 प्रतिशत"),
        ("−8%", "en", "minus 8 percent"),
        ("-8%", "hi", "माइनस 8 प्रतिशत"),
        ("3-4%", "en", "3-4 percent"),
        ("62 in 100", "en", "62 in 100"),
        ("100 में 62", "hi", "100 में 62"),
        ("25 bps", "en", "25 basis points"),
        ("25 bps", "hi", "25 बेसिस पॉइंट"),
        ("Q2 FY27", "en", "second quarter of financial year 27"),
        ("Q2 FY27", "hi", "वित्त वर्ष 27 की दूसरी तिमाही"),
        ("FY26", "en", "financial year 26"),
        ("NPA", "en", "N P A"),
        ("RBI", "hi", "आर बी आई"),
        ("NIFTY 50", "en", "Nifty fifty"),
        ("NIFTY 50", "hi", "निफ़्टी फ़िफ़्टी"),
        ("NIFTY", "en", "Nifty"),
        ("HDFCBANK", "en", "H D F C Bank"),
        ("HDFC Bank", "hi", "एच डी एफ़ सी बैंक"),
        ("Profit rose [S1].", "en", "Profit rose."),
        ("62 → 54", "en", "62 to 54"),
        ("62 → 54", "hi", "62 से 54"),
        ("Run 7 · done 📈", "en", "Run 7 done"),
        ("4w", "en", "4 weeks"),
        ("4w", "hi", "4 हफ़्ते"),
        ("१०० में ६२", "hi", "100 में 62"),
    ],
)
def test_normalise_table(text: str, lang: Lang, spoken: str) -> None:
    assert speech.normalise(text, lang) == spoken


def test_indian_amount_splits_units() -> None:
    assert speech.indian_amount("1001240", "en") == "10 lakh 1 thousand 240"
    assert speech.indian_amount("0", "en") == "0"
    assert speech.indian_amount("10000000", "hi") == "1 करोड़"


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_build_appends_learning_line_then_two_guardrail_sentences(lang: Lang) -> None:
    paragraphs = ["First idea. Second idea!", "A risk?"] if lang == "en" else ["पहली बात। दूसरी बात।", "जोखिम।"]
    opposite = "The chance line." if lang == "en" else "संभावना वाली बात।"
    text = speech.build(paragraphs, opposite, lang)
    shown = [s for b in [*paragraphs, opposite, speech.LEARNING_LINE[lang]] for s in SPLIT.split(b)]
    spoken = SPLIT.split(text)
    assert len(spoken) == len(shown) + 2
    assert text.endswith(speech.SPOKEN_GUARDRAIL[lang])


def test_build_keeps_sentence_count_when_normalising() -> None:
    paragraphs = ["NIM rose to 3.46% [S1]. Provisions were ₹3,573.62 crore.", "RBI raised rates by 25 bps."]
    text = speech.build(paragraphs, "Opposite.", "en")
    assert len(SPLIT.split(text)) == 3 + 1 + 1 + 2
    assert "[S1]" not in text
    assert "%" not in text
    assert "₹" not in text


def test_build_skips_empty_blocks() -> None:
    assert speech.build(["", "One."], "Two.", "en").startswith("One. Two.")


def test_speech_lang_and_fixed_lines() -> None:
    assert speech.SPEECH_LANG == {"en": "en-IN", "hi": "hi-IN"}
    assert audit_static([*speech.LEARNING_LINE.values(), *speech.SPOKEN_GUARDRAIL.values()]) == {}
