"""Market Shock: check one new item live and decide whether it may touch anything (design/dost/logic/market-shock.md).

The flow is fixed: received → scan → verify → research → debate → judge → risk (`models.STEPS`).

- `models`: the step order, titles and typed SSE payloads (api-contract §14).
- `store`: the `shocks` row, its `runs(kind="shock")` row, the feed row it owns, sha256 dedupe, quarantine.
- `presets`: the three bundled samples (`rate_hike`, `fake_fraud`, `trick_pdf`).
- `steps`: received, scan and verify. The scanner always runs on the raw input before any LLM call.
- `rethink`: what happens after a verified item (research → risk). A stub until #26 lands.
- `runner`: `run_shock`, the step machine with its 60 s cap, skips and the final `ShockResult`.
- `replay`: `SHOCK_REPLAY=1` only, when the provider is unreachable: a labelled recorded stream that writes nothing.

The router calls `app.services.shock`, never this package directly.
"""
