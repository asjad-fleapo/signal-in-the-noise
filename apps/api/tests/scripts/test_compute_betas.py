"""scripts/compute_betas.py: betas from the bundled closes, written as the JSON the API loads."""

from __future__ import annotations

import json
from pathlib import Path

from app.data import universe
from app.data.prices import Close
from app.portfolio import stress
from scripts import compute_betas


def test_compute_uses_the_index_and_defaults_without_history() -> None:
    index: list[Close] = [{"date": f"2026-01-{d:02d}", "close": 100.0 + d % 3} for d in range(1, 30)]

    def closes_of(key: str) -> list[Close]:
        return index if key in ("NSEI", "TCS") else []

    doc = compute_betas.compute(["TCS", "INFY"], closes_of)
    assert doc["betas"] == {"TCS": stress.DEFAULT_BETA, "INFY": stress.DEFAULT_BETA}  # under 60 returns
    assert doc["through"] == "2026-01-29"
    assert doc["window_days"] == stress.BETA_WINDOW


def test_compute_without_an_index_has_no_through_date() -> None:
    assert compute_betas.compute(["TCS"], lambda _k: [])["through"] is None


def test_main_writes_a_file_the_api_can_load(tmp_path: Path) -> None:
    out = compute_betas.main(["--out", str(tmp_path / "betas.json")])
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert set(doc["betas"]) == set(universe.TICKERS)
    assert stress.load_betas(out) == stress.load_betas()  # the shipped file is this script's output
