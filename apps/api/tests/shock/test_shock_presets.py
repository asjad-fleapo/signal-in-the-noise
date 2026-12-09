"""app/shock/presets.py: the three quick picks, their saved evidence and the sample tag."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from app.data.universe import IST
from app.feed import evidence
from app.shock import presets

AT = datetime(2026, 12, 10, 15, 42, tzinfo=IST)


@pytest.mark.parametrize("name", ["rate_hike", "fake_fraud"])
def test_ladder_presets_match_their_saved_copies(name: str) -> None:
    preset = presets.load(name, AT)
    trust = json.loads((evidence.TRUST_FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["item"]
    assert preset.raw.title == trust["title"]
    assert preset.raw.body == trust["body"]
    assert preset.raw.url == trust["url"]
    assert preset.raw.origin == trust["origin"]
    assert preset.evidence is not None
    assert preset.evidence.saved
    assert preset.raw.received_at == AT


@pytest.mark.parametrize("name", presets.PRESETS)
def test_every_preset_is_labelled_as_a_sample(name: str) -> None:
    raw = presets.load(name, AT).raw
    assert raw.claimed_source is not None
    assert raw.claimed_source.startswith("Sample")


def test_trick_pdf_is_the_bundled_file_with_no_saved_evidence() -> None:
    preset = presets.load("trick_pdf", AT)
    assert preset.evidence is None
    assert preset.raw.pdf == presets.TRICK_PDF.read_bytes()
    assert preset.raw.file_name == "TCS_analyst_note.pdf"


@pytest.mark.parametrize("name", ["", "RATE_HIKE", "../trust/rate_hike", "other"])
def test_unknown_presets_are_refused(name: str) -> None:
    with pytest.raises(KeyError):
        presets.load(name, AT)
