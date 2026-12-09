"""app/services/ledger.py: the ledger page and summary the report card reads, and their error mapping."""

from __future__ import annotations

import pytest

from app.core.errors import ApiError
from app.services import ledger as service
from tests.fixtures.report_card.seed import REVISED, resolve, seed_run


def test_empty_ledger_before_the_first_run() -> None:
    page = service.list_ledger()
    assert page.rows == []
    assert page.total == 0


def test_summary_before_the_first_run_is_no_run_yet() -> None:
    with pytest.raises(ApiError) as caught:
        service.get_summary()
    assert (caught.value.status, caught.value.code) == (404, "no_run_yet")


def test_every_version_oldest_first_and_only_the_last_is_current() -> None:
    run_id, ids = seed_run()
    page = service.list_ledger(limit=40)
    assert page.total == 40
    assert [r.id for r in page.rows] == sorted(ids)
    assert page.rows[0].id == "F-0281"
    assert run_id == 7
    for row in page.rows:
        assert [v.version for v in row.versions] == list(range(1, len(row.versions) + 1))
        assert [v.superseded for v in row.versions] == [True] * (len(row.versions) - 1) + [False]
    revised = [r for r in page.rows if len(r.versions) > 1]
    assert [r.ticker for r in revised] == list(REVISED)
    hdfc = revised[0]
    assert (hdfc.versions[0].p_yes, hdfc.versions[1].p_yes) == (62, 54)  # the worked example
    assert hdfc.versions[1].reason == "RBI shock 15:42"
    assert hdfc.versions[1].source_count == 7
    assert hdfc.name == "HDFC Bank"


def test_filters_and_paging() -> None:
    _, ids = seed_run()
    resolve(ids[5], 1)
    page = service.list_ledger(limit=8, offset=8)
    assert [r.id for r in page.rows] == sorted(ids)[8:16]
    assert page.total == 40
    only = service.list_ledger(ticker="tcs")
    assert [r.ticker for r in only.rows] == ["TCS"]
    assert only.total == 1
    yes = service.list_ledger(status="resolved_yes")
    assert [r.id for r in yes.rows] == [ids[5]]
    assert service.list_ledger(status="open").total == 39
    assert service.list_ledger(run=99).total == 0


def test_bad_filters_become_422() -> None:
    seed_run()
    with pytest.raises(ApiError) as caught:
        service.list_ledger(status="maybe")
    assert (caught.value.status, caught.value.code) == (422, "bad_request")
    with pytest.raises(ApiError):
        service.list_ledger(limit=0)


def test_summary_matches_the_ledger() -> None:
    _, ids = seed_run()
    summary = service.get_summary()
    page = service.list_ledger()
    current = [r.versions[-1].p_yes for r in page.rows]
    assert summary.run_id == 7
    assert (summary.open, summary.resolved, summary.revised) == (40, 0, 4)
    assert summary.avg_p_yes == round(sum(current) / 40, 1)
    assert summary.next_resolution == "2027-01-06"
    assert summary.brier_live is None
    resolve(ids[0], 0)
    after = service.get_summary(7)
    assert (after.open, after.resolved) == (39, 1)
    assert after.brier_live == round((54 / 100) ** 2, 4)  # HDFCBANK v2 said 54, it did not happen
