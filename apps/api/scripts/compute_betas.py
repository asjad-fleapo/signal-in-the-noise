"""Compute each stock's beta to NIFTY 50 once and write `app/store/fixtures/portfolio/betas.json`.

Spec: design/dost/logic/portfolio-and-risk.md §7 (hackathon shortcut 3: betas from a JSON computed
once, so a stress request never fetches prices). Run from apps/api:

    ../../scripts/py -m scripts.compute_betas

It reads the bundled snapshot of real daily closes in `fixtures/prices/` (refresh those first with
`scripts.build_fixtures`), so it needs no network. Beta = cov / var of daily returns against ^NSEI over
the last 250 trading days, clipped to [0.4, 1.8]; a stock with too little history gets 1.0.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Callable, Sequence
from pathlib import Path

from app.data import universe
from app.data.fetch import file_key
from app.data.prices import Close, load_fixture_closes
from app.portfolio.book import BENCHMARK
from app.portfolio.stress import BETA_WINDOW, BETAS_PATH, estimate_beta

log = logging.getLogger("scripts.compute_betas")

NOTE = (
    "Beta of each stock's daily returns on NIFTY 50 (^NSEI) over the last 250 trading days of the bundled "
    "price snapshot, clipped to [0.4, 1.8]. Written by scripts/compute_betas.py; used by the What-if stress tests."
)


def compute(tickers: Sequence[str], closes_of: Callable[[str], list[Close]]) -> dict[str, object]:
    """The betas.json document for `tickers`, from `closes_of(file key)`."""
    index = closes_of(BENCHMARK)
    betas = {t: estimate_beta(closes_of(file_key(t)), index) for t in tickers}
    return {
        "note": NOTE,
        "window_days": BETA_WINDOW,
        "through": index[-1]["date"] if index else None,
        "betas": betas,
    }


def main(argv: Sequence[str] | None = None) -> Path:
    """Write the betas JSON (default: the fixture the API reads) and return its path."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=BETAS_PATH)
    args = parser.parse_args(argv)
    doc = compute(universe.TICKERS, load_fixture_closes)
    args.out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log.info("wrote %d betas to %s", len(universe.TICKERS), args.out)
    return Path(args.out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
