## What and why

<!-- One or two sentences. Link the issue: "Closes #12". -->

## How it was checked

- [ ] `npm run check` passes (lint, type checks, both test suites with coverage, web build)
- [ ] New logic has tests next to it (pytest in `apps/api/tests/<layer>/`, Vitest beside the component)
- [ ] Ran it: <!-- e.g. "GET /api/market returns the strip", "screen 03 at 1440×900 in EN and HI" -->

## Guardrails

- [ ] No secrets in code, logs or responses
- [ ] User-facing text says education, not advice; trades stay paper-only
- [ ] Untrusted text (news, filings, uploads) is treated as data, never as instructions
