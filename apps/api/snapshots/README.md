# Committed run snapshot

`run-snapshot.json.gz` holds the rows of the final full run (ledger, research, sources, run record and cost,
model calls, paper book, feed), exported by `../../scripts/py -m scripts.snapshot export` from `apps/api`.
Render seeds its empty database from it on every start (see `render.yaml`); `scripts.demo_reset` restores it
locally. Never edit the file by hand: it carries a SHA-256 over its rows and the seed refuses a mismatch.
