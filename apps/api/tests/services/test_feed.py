"""Feed service: filter parsing, seeding, presets with saved copies, free-form always live, error mapping."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import ApiError
from app.feed import evidence
from app.feed.ingest import RawItem
from app.guardrails.trust_ladder import Claim, Evidence
from app.services import feed as service
from app.store.db import session

T0 = datetime.fromisoformat("2026-12-09T15:00:00+05:30")


def sources() -> int:
    with session() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0])


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> list[Claim]:
    """Live evidence that finds nothing, recording the claims it was asked about."""
    seen: list[Claim] = []

    def live(claim: Claim, *, mirror_hosts: Any = ()) -> Evidence:
        seen.append(claim)
        return Evidence()

    monkeypatch.setattr(evidence, "live_evidence", live)
    return seen


# ---------- parsing ----------


def test_parse_trusts_accepts_comma_lists_in_ladder_order() -> None:
    assert service.parse_trusts("Injection, rejected") == ["rejected", "injection"]
    assert service.parse_trusts(None) == []
    assert service.parse_trusts(" , ") == []


def test_parse_trusts_refuses_unknown_values() -> None:
    with pytest.raises(ApiError) as info:
        service.parse_trusts("rejected,maybe")
    assert (info.value.status, info.value.code) == (422, "bad_filter")


def test_parse_tickers_normalises_and_refuses_outsiders() -> None:
    assert service.parse_tickers("tcs,HDFCBANK") == ["TCS", "HDFCBANK"]
    with pytest.raises(ApiError) as info:
        service.parse_tickers("TCS,ACME")
    assert (info.value.status, info.value.code) == (404, "unknown_ticker")


def test_too_many_filter_values_are_refused() -> None:
    with pytest.raises(ApiError) as info:
        service.parse_tickers(",".join(["TCS"] * 11))
    assert info.value.code == "bad_filter"


# ---------- seeding and reading ----------


def test_an_empty_feed_shows_the_six_seeded_samples() -> None:
    page = service.get_feed()
    assert len(page.items) == 6
    assert page.counts == {"verified": 2, "unverified": 1, "rejected": 2, "injection": 1}
    assert all((i.claimed_source or "").startswith("Sample") for i in page.items)
    assert all(i.reasons and i.trust_reason for i in page.items)
    assert sources() == 2  # only the two verified samples became sources


def test_seeding_runs_once() -> None:
    assert service.ensure_seeded() == 6
    assert service.ensure_seeded() == 0
    assert len(service.get_feed().items) == 6


def test_filters_and_limit() -> None:
    page = service.get_feed(trust="rejected,injection")
    assert sorted(i.trust for i in page.items) == ["injection", "rejected", "rejected"]
    assert page.counts["verified"] == 2  # counts cover the whole feed
    assert {i.title for i in service.get_feed(ticker="TCS").items} == {
        "TCS will 3x by March 🚀🚀",
        "TCS_analyst_note.pdf",
    }
    assert len(service.get_feed(limit=2).items) == 2


def test_seeded_fake_fraud_has_the_burst_and_three_reasons() -> None:
    fraud = next(i for i in service.get_feed(trust="rejected").items if "arrested" in i.title)
    assert [r.ok for r in fraud.reasons] == [False, False, False]
    assert fraud.burst is not None
    assert sum(fraud.burst.per_minute) == fraud.burst.accounts == 140


def test_seed_paths_cannot_leave_the_fixtures_folder() -> None:
    with pytest.raises(ValueError, match="outside the fixtures"):
        service.ensure_seeded([{"origin": "user", "title": "x", "file": "../../../../etc/hosts"}])


def test_seed_entry_without_a_time_is_received_now() -> None:
    assert service.ensure_seeded([{"origin": "user", "title": "Quiet markets", "evidence": {}}]) == 1
    (item,) = service.get_feed().items
    assert item.trust == "unverified"
    assert datetime.fromisoformat(item.received_at).year >= 2026


def test_seed_entries_read_the_bundled_file(tmp_path: Path) -> None:
    path = tmp_path / "seed.json"
    path.write_text('{"items": [{"origin": "user", "title": "a"}]}')
    assert service.seed_entries(path) == [{"origin": "user", "title": "a"}]
    assert len(service.seed_entries()) == 6


# ---------- presets and live ingest ----------


def test_rate_hike_preset_is_verified_from_saved_copies(offline: list[Claim]) -> None:
    item, verdict = service.ingest_preset("rate_hike", T0, shock_id="shk_0001")
    assert item.trust == "verified"
    assert item.shock_id == "shk_0001"
    assert verdict is not None
    assert verdict.saved
    assert verdict.row == 1
    assert offline == []  # the preset never goes live
    assert sources() == 1


def test_fake_fraud_preset_is_rejected() -> None:
    item, _ = service.ingest_preset("fake_fraud", T0)
    assert item.trust == "rejected"
    assert len(item.reasons) == 3
    assert item.burst is not None


def test_the_same_text_pasted_free_form_never_reads_saved_copies(
    offline: list[Claim], monkeypatch: pytest.MonkeyPatch
) -> None:
    preset = evidence.load_preset("rate_hike")

    def no_saved(_name: str) -> evidence.PresetItem:
        raise AssertionError("free-form input must not load saved evidence")

    monkeypatch.setattr(evidence, "load_preset", no_saved)
    item, verdict = service.ingest_live(RawItem(origin="user", title=preset.title, url=preset.url, received_at=T0))
    assert len(offline) == 1
    assert offline[0].text == preset.title
    assert item.trust != "verified"
    assert verdict is not None
    assert not verdict.saved
    assert sources() == 0


def test_live_ingest_uses_the_settings_mirror_hosts(set_env: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []

    def live(claim: Claim, *, mirror_hosts: Any = ()) -> Evidence:
        seen.append(list(mirror_hosts))
        return Evidence()

    monkeypatch.setattr(evidence, "live_evidence", live)
    set_env(OFFICIAL_MIRROR_HOSTS="feed.organiser.dev")
    service.ingest_live(RawItem(origin="user", title="Some news", received_at=T0))
    assert seen == [["feed.organiser.dev"]]


def test_unknown_preset_is_a_422() -> None:
    with pytest.raises(ApiError) as info:
        service.ingest_preset("trick_pdf", T0)
    assert (info.value.status, info.value.code) == (422, "unknown_preset")


@pytest.mark.parametrize(
    ("kwargs", "status", "code"),
    [({"body": "x" * 4001}, 422, "too_long"), ({"pdf": b"x" * (5 * 1024 * 1024 + 1)}, 413, "file_too_large")],
)
def test_oversized_input_maps_to_contract_errors(
    offline: list[Claim], kwargs: dict[str, Any], status: int, code: str
) -> None:
    with pytest.raises(ApiError) as info:
        service.ingest_live(RawItem(origin="user", title="t", received_at=T0, **kwargs))
    assert (info.value.status, info.value.code) == (status, code)
