"""Run the research desk from the command line and wait for it (design/dost/logic/pipeline.md §8).

From apps/api:

    ../../scripts/py -m scripts.run_full                       # all 40 stocks
    ../../scripts/py -m scripts.run_full --tickers HDFCBANK,TCS
    ../../scripts/py -m scripts.run_full --offline             # bundled snapshots only, no live fetch

It reads the model key from apps/api/.env (never committed; `--env-file` for another file, and variables
already set in the shell win). It prints the measured calls, tokens, rupees
and time from `llm_calls`, the numbers to report, and exits 1 unless the run ended done or partial.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path

from dotenv import load_dotenv

from app.agents.pack import OFFLINE
from app.data import universe
from app.domain.models import Run
from app.services import runs
from app.store.db import init_db

log = logging.getLogger("scripts.run_full")

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"  # apps/api/.env


def parse_tickers(raw: str | None) -> list[str] | None:
    """`"HDFCBANK, tcs"` → ["HDFCBANK", "TCS"]; None for all 40. Unknown tickers raise ValueError."""
    if not raw:
        return None
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    unknown = [t for t in tickers if t not in universe.TICKERS]
    if unknown or not tickers:
        raise ValueError(f"unknown tickers: {', '.join(unknown) or raw}")
    return tickers


def summary(run: Run) -> str:
    """One line with the run's measured figures."""
    c = run.cost
    return (
        f"run {run.id} {run.status}: {run.stocks_done}/{run.stocks_total} stocks, {c.llm_calls} calls, "
        f"{c.input_tokens} in / {c.output_tokens} out tokens, ₹{c.inr:.2f} (${c.usd:.3f}), {c.seconds:.0f} s, "
        f"cache hits {c.cache_hit_pct:.0f}%, model {run.model.provider}/{run.model.model}"
    )


async def run(tickers: Sequence[str] | None, *, offline: bool = False) -> Run:
    """Start a run, wait for it to finish, and return it as the API shows it."""
    run_id = await runs.start_run(tickers, fetchers=OFFLINE if offline else None)
    log.info("run %s started", run_id)
    await runs.wait(run_id)
    return runs.get_run(run_id)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, run, print the measured summary."""
    parser = argparse.ArgumentParser(description="Run the research desk (full run or chosen tickers).")
    parser.add_argument("--tickers", help="comma-separated tickers to re-run (default: all 40)")
    parser.add_argument("--offline", action="store_true", help="use bundled snapshots only")
    parser.add_argument("--env-file", type=Path, default=ENV_FILE, help="settings file (default apps/api/.env)")
    args = parser.parse_args(argv)
    if args.env_file.is_file():
        # Like the API server (app/main.py): without this the run starts keyless and every stock falls back.
        load_dotenv(args.env_file, override=False)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        tickers = parse_tickers(args.tickers)
    except ValueError as exc:
        log.error("run_full: %s", exc)
        return 2
    init_db()
    result = asyncio.run(run(tickers, offline=args.offline))
    log.info("%s", summary(result))
    return 0 if result.status in ("done", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
