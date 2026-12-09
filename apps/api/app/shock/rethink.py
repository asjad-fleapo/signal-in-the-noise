"""After a verified item: research → debate → judge → risk (market-shock.md §2 and §5). Handed to #26.

`rethink(ctx)` gets the context of an item that passed scan and verify (`ctx.verdict.trust == "verified"`,
`ctx.item.tickers` from code). The real version runs its steps through `steps.run_step(ctx, step, fn)`,
which sends each step's `active` and end events, and sends `receipt`, `turn`, `diff` and `portfolio`
events with `ctx.emit`. It returns a `Rethought`; the runner sends `skip` for any step it did not run,
then `cost` and `done`. Only this path may write ledger versions or trades, in one transaction.

Until #26 lands this is a stub: a verified item is held, and nothing is written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.domain.models import Receipt, ShockDiff, ShockPortfolio
from app.shock.steps import ShockContext

NO_CHANGE = "Checked & true, and it does not change our view."


@dataclass(frozen=True)
class Rethought:
    """What the re-think produced. `held` means verified but nothing changed (no diffs, no ledger rows)."""

    outcome: Literal["changed", "held"]
    judge_text: str | None = None
    diffs: list[ShockDiff] = field(default_factory=list)
    new_receipts: list[Receipt] = field(default_factory=list)
    portfolio: ShockPortfolio | None = None
    ledger_rows_written: int = 0
    stocks_rethought: int = 0


async def rethink(ctx: ShockContext) -> Rethought:
    """Stub (#26 replaces it): the item is real, and our view stays as it is."""
    del ctx  # the real version reads the verified item from here
    return Rethought(outcome="held", judge_text=NO_CHANGE)
