"""The three Market Shock quick picks (market-shock.md §6): `rate_hike`, `fake_fraud`, `trick_pdf`.

A preset is a sample, so its ladder checks read the saved copies in `fixtures/trust/{preset}.json`
(`app.feed.evidence.load_preset`). This module is the only shock path that reads them: free-form input
is always checked live. `trick_pdf` has no saved evidence because the scanner stops it before the ladder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, get_args

from app.data.fetch import FIXTURES_DIR
from app.feed import evidence
from app.feed.ingest import RawItem
from app.guardrails.trust_ladder import Evidence

SHOCK_FIXTURES = FIXTURES_DIR / "shock"
PresetName = Literal["rate_hike", "fake_fraud", "trick_pdf"]
PRESETS: tuple[PresetName, ...] = get_args(PresetName)
TRICK_PDF = SHOCK_FIXTURES / "TCS_analyst_note.pdf"
TRICK_PDF_SOURCE = 'Sample · uploaded PDF, "analyst note"'


@dataclass(frozen=True)
class Preset:
    """A sample item ready to submit, and the saved evidence its ladder checks read (None for trick_pdf)."""

    name: PresetName
    raw: RawItem
    evidence: Evidence | None


def _ladder_preset(name: PresetName, received_at: datetime) -> Preset:
    data = json.loads((SHOCK_FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    item = data["item"]
    raw = RawItem(
        origin=item["origin"],
        title=item["title"],
        body=item.get("body", ""),
        url=item.get("url"),
        claimed_source=item.get("claimed_source"),
        received_at=received_at,
    )
    return Preset(name=name, raw=raw, evidence=evidence.load_preset(name).evidence)


def _trick_pdf(received_at: datetime, path: Path = TRICK_PDF) -> Preset:
    raw = RawItem(
        origin="user",
        title=path.name,
        file_name=path.name,
        pdf=path.read_bytes(),
        claimed_source=TRICK_PDF_SOURCE,
        received_at=received_at,
    )
    return Preset(name="trick_pdf", raw=raw, evidence=None)


def load(name: str, received_at: datetime) -> Preset:
    """The named preset. Raises KeyError for anything else."""
    for preset in PRESETS:
        if name == preset:
            return _trick_pdf(received_at) if preset == "trick_pdf" else _ladder_preset(preset, received_at)
    raise KeyError(name)
