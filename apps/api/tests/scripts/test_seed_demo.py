"""scripts/seed_demo.py: refuses production, writes one fixture run once, and its numbers follow the rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import API_ROOT
from app.data.prices import load_fixture_closes
from app.store.db import session
from scripts import seed_demo
from tests.fixtures.readapi import seed


def test_refuses_production_environments(tmp_path: Path) -> None:
    db = tmp_path / "x.db"
    with pytest.raises(seed_demo.SeedRefusedError):
        seed_demo.check_safe(db, {"RENDER": "true"})
    with pytest.raises(seed_demo.SeedRefusedError):
        seed_demo.check_safe(db, {"APP_ENV": "Production"})
    with pytest.raises(seed_demo.SeedRefusedError):
        seed_demo.check_safe(Path("/var/data/dost.db"), {})
    seed_demo.check_safe(db, {})
    seed_demo.check_safe(API_ROOT / "var" / "dost.db", {})


def test_seed_refuses_through_main(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RENDER", "true")
    assert seed_demo.main() == 2
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


def test_seeds_once_and_labels_the_run_fixture() -> None:
    report = seed()
    assert report.forecasts == 40
    assert report.source_id == "src_hdfcbank_q2fy27"
    assert not report.skipped
    again = seed()
    assert again.skipped
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1
        assert (
            conn.execute("SELECT model_json FROM runs").fetchone()[0] == '{"provider": "fixture", "model": "fixture"}'
        )
        assert conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0] == 40
    assert seed_demo.main() == 0  # a second run through the CLI is a no-op


def test_price_signal_and_sizing() -> None:
    p_raw, close = seed_demo.p_raw_for("HDFCBANK", [])  # no NIFTY history: a coin flip
    assert p_raw == 50
    assert close > 0
    assert seed_demo.p_raw_for("NOT_A_TICKER", []) == (50, 1.0)
    p_raw, _ = seed_demo.p_raw_for("HDFCBANK", load_fixture_closes("NSEI"))
    assert 30 <= p_raw <= 70
    assert seed_demo.suggested_weight(51) == 0.0
    assert seed_demo.suggested_weight(62) == 6.0
    assert seed_demo.suggested_weight(80) == 10.0
    assert "no practice money" in seed_demo.weight_reason(51, 0.0)
    assert "6% of practice money" in seed_demo.weight_reason(62, 6.0)


def test_a_quote_missing_from_its_passage_stops_the_seed() -> None:
    source = seed_demo._add_filing("HDFCBANK")
    recipe = {"receipts": [{"label": "S1", "passage": "p1:c1", "quote": "not in the filing", "chip": "x", "plain": {}}]}
    with pytest.raises(ValueError, match="S1"):
        seed_demo._receipts(recipe, source)
