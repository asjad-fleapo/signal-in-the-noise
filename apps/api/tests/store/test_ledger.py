"""app/store/ledger.py: append-only versioned writes and the reads behind forecasts, ledger and summary."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

import pytest

from app.data.universe import IST
from app.forecast.calibrate import Shrink
from app.store import ledger
from app.store.db import session
from app.store.ledger import LedgerError, NewForecast

K = Shrink(k_hi=0.62, k_lo=0.93)
RUN7_AT = datetime(2026, 12, 9, 15, 30, tzinfo=IST)  # base 9 Dec 2026, resolves 6 Jan 2027
HDFC = NewForecast(
    index=0,
    ticker="HDFCBANK",
    name="HDFC Bank",
    sector="Banks",
    p_raw=69,
    p_bull=76,
    p_bear=62,
    source_count=6,
    base_close=1700.0,
    nifty_base_close=24000.0,
)


def _universe() -> list[NewForecast]:
    others = [
        replace(HDFC, index=i, ticker=f"STOCK{i:02d}", name=f"Stock {i}", p_raw=40 + i, source_count=i % 9)
        for i in range(1, 40)
    ]
    return [HDFC, *others]


def _run(conn: sqlite3.Connection, kind: str = "full") -> int:
    cur = conn.execute(
        "INSERT INTO runs(kind, status, started_at) VALUES (?, 'done', '2026-12-09T09:00:00+05:30')", (kind,)
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def _count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0])


def _publish_run(rows: list[NewForecast] | None = None, at: datetime = RUN7_AT) -> tuple[int, list[str]]:
    with session() as conn:
        run_id = _run(conn)
        ids = ledger.insert_v1_batch(conn, run_id, rows or _universe(), k=K, committed_at=at)
    return run_id, ids


def _revise(
    fid: str,
    at: datetime = RUN7_AT + timedelta(minutes=12),
    reason: str = "RBI shock 15:42",
    p_raw: int = 56,
    source_count: int = 7,
) -> int:
    """HDFCBANK v2 from the worked example: bull 63, bear 49."""
    with session() as conn:
        return ledger.insert_revision(
            conn,
            fid,
            run_id=_run(conn, "shock"),
            p_raw=p_raw,
            p_bull=63,
            p_bear=49,
            source_count=source_count,
            reason=reason,
            k=K,
            committed_at=at,
        )


def _resolve(fid: str, outcome: Literal[0, 1]) -> None:
    with session() as conn:
        ledger.insert_resolution(conn, fid, outcome=outcome, stock_return=0.02, nifty_return=0.01)


# ---- dates and ids ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("at", "base", "resolves"),
    [
        (RUN7_AT, date(2026, 12, 9), date(2027, 1, 6)),  # commit at the close counts that day
        (datetime(2026, 12, 9, 10, 0, tzinfo=IST), date(2026, 12, 8), date(2027, 1, 5)),  # intraday: last close
        (datetime(2026, 12, 12, 11, 0, tzinfo=IST), date(2026, 12, 11), date(2027, 1, 8)),  # Saturday
        (datetime(2026, 11, 27, 16, 0, tzinfo=IST), date(2026, 11, 27), date(2026, 12, 28)),  # lands on 25 Dec
        (datetime(2026, 12, 29, 15, 45, tzinfo=IST), date(2026, 12, 29), date(2027, 1, 27)),  # lands on 26 Jan
    ],
)
def test_base_and_resolution_dates(at: datetime, base: date, resolves: date) -> None:
    assert ledger.base_date(at) == base
    assert ledger.resolves_on(at) == resolves


def test_utc_commit_times_are_read_in_ist() -> None:
    utc = datetime(2026, 12, 9, 10, 0, tzinfo=IST).astimezone(UTC)  # 10:00 IST
    assert ledger.base_date(utc) == date(2026, 12, 8)
    assert ledger.ist_iso(utc) == "2026-12-09T10:00:00+05:30"


def test_naive_times_are_refused() -> None:
    with pytest.raises(LedgerError, match="timezone-aware"):
        ledger.ist_iso(datetime(2026, 12, 9, 15, 30))  # noqa: DTZ001 (the point of the test)


def test_question_and_ids() -> None:
    assert ledger.question_for(date(2027, 1, 6)) == "Beats NIFTY 50 by 6 Jan 2027?"
    assert ledger.forecast_id(7, 0) == "F-0281"
    assert ledger.forecast_id(7, 39) == "F-0320"
    for bad in (-1, 40):
        with pytest.raises(LedgerError, match="universe index"):
            ledger.forecast_id(7, bad)


# ---- version 1 batch --------------------------------------------------------------------------


def test_v1_batch_writes_40_rows_with_one_commit_time() -> None:
    run_id, ids = _publish_run()
    assert ids[0] == f"F-{run_id * 40 + 1:04d}"
    assert len(ids) == 40
    with session() as conn:
        assert _count(conn) == 40
        stamps = {r[0] for r in conn.execute("SELECT DISTINCT committed_at FROM forecast_versions")}
        row = conn.execute("SELECT * FROM forecast_versions WHERE ticker = 'HDFCBANK'").fetchone()
    assert stamps == {"2026-12-09T15:30:00+05:30"}
    assert (row["p_yes"], row["band_lo"], row["band_hi"], row["p_raw"]) == (62, 55, 68, 69)
    assert (row["version"], row["reason"]) == (1, None)
    assert (row["base_date"], row["resolves_on"]) == ("2026-12-09", "2027-01-06")
    assert row["question"] == "Beats NIFTY 50 by 6 Jan 2027?"
    assert (row["base_close"], row["nifty_base_close"]) == (1700.0, 24000.0)


def test_v1_batch_defaults_to_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ledger, "now_ist", lambda: RUN7_AT)
    with session() as conn:
        ledger.insert_v1_batch(conn, _run(conn), [HDFC], k=K)
        assert conn.execute("SELECT committed_at FROM forecast_versions").fetchone()[0] == "2026-12-09T15:30:00+05:30"


def test_v1_batch_failure_mid_batch_leaves_no_rows() -> None:
    rows = _universe()
    rows[20] = replace(rows[20], p_raw=101)  # publish() refuses it half-way through
    with session() as conn:
        run_id = _run(conn)
        with pytest.raises(ValueError, match="p_raw"):
            ledger.insert_v1_batch(conn, run_id, rows, k=K, committed_at=RUN7_AT)
        assert _count(conn) == 0


def test_v1_batch_sql_failure_rolls_back_only_the_batch() -> None:
    run_id, _ = _publish_run([HDFC])
    again = [replace(HDFC, index=i, ticker=f"S{i}") for i in (1, 2, 3)] + [HDFC]
    with session() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="previous \\+ 1"):
            ledger.insert_v1_batch(conn, run_id, again, k=K, committed_at=RUN7_AT)
        assert _count(conn) == 1


def test_v1_batch_leaves_the_commit_to_the_caller() -> None:
    seen: list[int] = []

    def write_then_fail() -> None:
        with session() as conn:
            ledger.insert_v1_batch(conn, _run(conn), [HDFC], k=K, committed_at=RUN7_AT)
            seen.append(_count(conn))
            raise RuntimeError("pipeline failed after writing")

    with pytest.raises(RuntimeError):
        write_then_fail()
    assert seen == [1]
    with session() as conn:
        assert _count(conn) == 0


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "at least one"),
        ([HDFC, replace(HDFC, index=1)], "only once"),
        ([HDFC, replace(HDFC, ticker="OTHER")], "only once"),
        ([replace(HDFC, base_close=0.0)], "positive"),
        ([replace(HDFC, nifty_base_close=-1.0)], "positive"),
        ([replace(HDFC, source_count=-1)], "source_count"),
    ],
)
def test_v1_batch_validates_rows(rows: list[NewForecast], message: str) -> None:
    with session() as conn:
        run_id = _run(conn)
        with pytest.raises(LedgerError, match=message):
            ledger.insert_v1_batch(conn, run_id, rows, k=K, committed_at=RUN7_AT)


# ---- revisions --------------------------------------------------------------------------------


def test_revision_keeps_v1_basis_and_needs_a_reason() -> None:
    _, ids = _publish_run()
    assert _revise(ids[0], reason="  RBI shock 15:42 ") == 2
    with session() as conn:
        v1, v2 = conn.execute("SELECT * FROM forecast_versions WHERE forecast_id = ? ORDER BY version", (ids[0],))
    for col in ("question", "base_date", "base_close", "nifty_base_close", "resolves_on", "ticker", "name", "sector"):
        assert v2[col] == v1[col], col
    assert (v2["p_yes"], v2["band_lo"], v2["band_hi"]) == (54, 47, 60)
    assert (v2["reason"], v2["committed_at"]) == ("RBI shock 15:42", "2026-12-09T15:42:00+05:30")
    assert v2["run_id"] != v1["run_id"]
    assert _revise(ids[0], reason="second look", p_raw=50) == 3


@pytest.mark.parametrize("reason", ["", "   ", "x" * 201])
def test_revision_refuses_a_missing_or_huge_reason(reason: str) -> None:
    _, ids = _publish_run([HDFC])
    with pytest.raises(LedgerError, match="reason"):
        _revise(ids[0], reason=reason)


def test_revision_refuses_unknown_ids_and_bad_counts() -> None:
    _, ids = _publish_run([HDFC])
    with pytest.raises(LedgerError, match="unknown forecast"):
        _revise("F-9999")
    with pytest.raises(LedgerError, match="source_count"):
        _revise(ids[0], source_count=-1)


def test_revision_refused_on_or_after_the_resolution_date() -> None:
    _, ids = _publish_run([HDFC])
    assert _revise(ids[0], at=datetime(2027, 1, 5, 23, 59, tzinfo=IST)) == 2
    for at in (datetime(2027, 1, 6, 0, 1, tzinfo=IST), datetime(2027, 2, 1, 12, 0, tzinfo=IST)):
        with pytest.raises(LedgerError, match="too late"):
            _revise(ids[0], at=at)


def test_revision_after_resolution_hits_the_trigger() -> None:
    _, ids = _publish_run([HDFC])
    _resolve(ids[0], 1)
    with pytest.raises(sqlite3.IntegrityError, match="already resolved"):
        _revise(ids[0])
    with session() as conn:
        assert _count(conn) == 1


def test_revision_uses_now_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _, ids = _publish_run([HDFC])
    monkeypatch.setattr(ledger, "now_ist", lambda: RUN7_AT + timedelta(hours=1))
    with session() as conn:
        ledger.insert_revision(
            conn, ids[0], run_id=1, p_raw=60, p_bull=None, p_bear=None, source_count=2, reason="r", k=K
        )
        stamp = conn.execute("SELECT committed_at FROM forecast_versions WHERE version = 2").fetchone()[0]
    assert stamp == "2026-12-09T16:30:00+05:30"


# ---- reads ------------------------------------------------------------------------------------


def test_current_forecasts_empty_before_the_first_run() -> None:
    with session() as conn:
        assert ledger.current_forecasts(conn) == []
        assert ledger.latest_run_id(conn) is None
        assert ledger.summary(conn) is None
        assert ledger.ledger_rows(conn) == ([], 0)


def test_current_forecasts_returns_latest_versions_with_prev() -> None:
    run_id, ids = _publish_run()
    _revise(ids[0])
    with session() as conn:
        current = ledger.current_forecasts(conn, quotes={"HDFCBANK": (1712.5, 0.7)})
    assert len(current) == 40
    hdfc, other = current[0], current[1]
    assert (hdfc.id, hdfc.version, hdfc.p_yes, hdfc.band, hdfc.reason) == (ids[0], 2, 54, (47, 60), "RBI shock 15:42")
    assert hdfc.prev is not None
    assert (hdfc.prev.p_yes, hdfc.prev.band, hdfc.prev.version) == (62, (55, 68), 1)
    assert hdfc.prev.committed_at == "2026-12-09T15:30:00+05:30"
    assert (hdfc.price, hdfc.change_pct, hdfc.status, hdfc.outcome) == (1712.5, 0.7, "open", None)
    assert (other.version, other.prev, other.price, other.change_pct) == (1, None, 1700.0, 0.0)
    assert other.run_id == run_id


def test_current_forecasts_picks_the_run() -> None:
    first, _ = _publish_run([HDFC])
    second, _ = _publish_run([HDFC, replace(HDFC, index=1, ticker="TCS")])
    with session() as conn:
        assert ledger.latest_run_id(conn) == second
        assert len(ledger.current_forecasts(conn)) == 2
        assert [f.run_id for f in ledger.current_forecasts(conn, run=first)] == [first]
        assert ledger.current_forecasts(conn, run=999) == []


def test_resolved_status_and_outcome() -> None:
    _, ids = _publish_run([HDFC, replace(HDFC, index=1, ticker="TCS"), replace(HDFC, index=2, ticker="INFY")])
    _resolve(ids[0], 1)
    _resolve(ids[1], 0)
    with session() as conn:
        statuses = [(f.status, f.outcome, f.resolved_at is not None) for f in ledger.current_forecasts(conn)]
    assert statuses == [("resolved_yes", 1, True), ("resolved_no", 0, True), ("open", None, False)]


def test_ledger_rows_list_every_version_oldest_first() -> None:
    _, ids = _publish_run()
    _revise(ids[0])
    with session() as conn:
        rows, total = ledger.ledger_rows(conn, ticker="hdfcbank")
    assert total == 1
    row = rows[0]
    assert (row.id, row.name, row.status, row.resolves_on, row.source_count) == (
        ids[0],
        "HDFC Bank",
        "open",
        "2027-01-06",
        7,
    )
    assert [(v.version, v.p_yes, v.superseded, v.source_count) for v in row.versions] == [
        (1, 62, True, 6),
        (2, 54, False, 7),
    ]
    assert row.versions[1].reason == "RBI shock 15:42"


def test_ledger_rows_filter_and_page() -> None:
    _, ids = _publish_run()
    _resolve(ids[3], 1)
    with session() as conn:
        page, total = ledger.ledger_rows(conn, limit=10, offset=35)
        assert (len(page), total) == (5, 40)
        assert page[0].id == ids[35]
        resolved, n = ledger.ledger_rows(conn, status="resolved_yes")
        assert (n, resolved[0].id) == (1, ids[3])
        assert ledger.ledger_rows(conn, status="open")[1] == 39
        assert ledger.ledger_rows(conn, ticker="NOPE") == ([], 0)


@pytest.mark.parametrize(
    "kwargs", [{"limit": 0}, {"limit": 201}, {"offset": -1}, {"status": "closed"}, {"status": "OPEN"}]
)
def test_ledger_rows_validate_filters(kwargs: dict[str, Any]) -> None:
    with session() as conn, pytest.raises(LedgerError):
        ledger.ledger_rows(conn, **kwargs)


def test_summary_before_any_resolution() -> None:
    run_id, ids = _publish_run()
    _revise(ids[0])
    _revise(ids[5])
    with session() as conn:
        s = ledger.summary(conn)
        expected_avg = round(sum(f.p_yes for f in ledger.current_forecasts(conn)) / 40, 1)
    assert s is not None
    assert (s.run_id, s.open, s.resolved, s.next_resolution, s.brier_live, s.revised) == (
        run_id,
        40,
        0,
        "2027-01-06",
        None,
        2,
    )
    assert s.avg_p_yes == expected_avg


def test_summary_scores_resolved_forecasts() -> None:
    _, ids = _publish_run([HDFC, replace(HDFC, index=1, ticker="TCS", p_raw=40)])
    _revise(ids[0])  # 54 is the version scored, not v1's 62
    _resolve(ids[0], 1)
    with session() as conn:
        s = ledger.summary(conn)
    assert s is not None
    assert (s.open, s.resolved, s.brier_live, s.next_resolution) == (1, 1, round((0.54 - 1) ** 2, 4), "2027-01-06")
    _resolve(ids[1], 0)
    with session() as conn:
        done = ledger.summary(conn)
    assert done is not None
    assert (done.open, done.resolved, done.next_resolution) == (0, 2, "2027-01-06")


def test_summary_unknown_run_is_none() -> None:
    _publish_run([HDFC])
    with session() as conn:
        assert ledger.summary(conn, run=42) is None


def test_due_for_resolution() -> None:
    _, ids = _publish_run([HDFC, replace(HDFC, index=1, ticker="TCS")])
    with session() as conn:
        assert ledger.due_for_resolution(conn, date(2027, 1, 5)) == []
        due = ledger.due_for_resolution(conn, date(2027, 1, 6))
    assert [d.forecast_id for d in due] == ids
    assert due[0] == ledger.Due(ids[0], "HDFCBANK", date(2026, 12, 9), date(2027, 1, 6), 1700.0, 24000.0)
    _resolve(ids[0], 1)
    with session() as conn:
        assert [d.forecast_id for d in ledger.due_for_resolution(conn, date(2027, 2, 1))] == [ids[1]]


def test_resolution_time_is_ist(monkeypatch: pytest.MonkeyPatch) -> None:
    _, ids = _publish_run([HDFC])
    monkeypatch.setattr(ledger, "now_ist", lambda: datetime(2027, 1, 6, 16, 5, tzinfo=IST))
    _resolve(ids[0], 0)
    with session() as conn:
        assert conn.execute("SELECT resolved_at FROM resolutions").fetchone()[0] == "2027-01-06T16:05:00+05:30"


def test_reads_work_without_a_row_factory() -> None:
    _publish_run([HDFC])
    with session() as conn:
        conn.row_factory = None
        assert ledger.current_forecasts(conn)[0].ticker == "HDFCBANK"
