# 0002: SQLite with an append-only forecast ledger

**Status:** Accepted

**Context.** Forecasts are only credible if they can't be quietly edited after the outcome is known. The data is small (40 stocks, a few runs a day) and the free hosting plan has no managed database.

**Decision.** Use SQLite through the Python standard library, one file at `DB_PATH`. The ledger table `forecast_versions` is append-only, enforced by the database itself: triggers abort any `UPDATE` or `DELETE`, a revision is a new row with `version + 1`, and a `CHECK` makes a reason mandatory for every version after the first.

**Consequences.**
- Tamper-resistance doesn't depend on application code being correct; tests in `apps/api/tests/store/` prove the triggers fire.
- No ORM: queries are plain SQL with bound parameters, and nested objects are JSON columns.
- On Render the file must sit on a persistent disk (or the ledger must be exported) to survive redeploys.
