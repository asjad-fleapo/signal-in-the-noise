"""The news feed: every outside item is hashed, scanned, matched to stocks, graded by the trust ladder and stored.

- `ingest`: the per-item pipeline (trust-and-injection.md §1). Only `verified` items become citable sources.
- `evidence`: what the ladder looks at, gathered live (5 s budget) or, for presets and samples only, saved copies.
- `repo`: the `feed` table (insert, list with filters, counts, caught today). Parameterised SQL only.
"""
