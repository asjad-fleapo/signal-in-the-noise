# Security policy

Signal in the Noise is a hackathon project for investor education. It holds no real money and places no real orders, but it does hold LLM API keys and it reads untrusted text (news, filings, user uploads), so we take reports seriously.

## Reporting a vulnerability

Please do **not** describe a vulnerability in a public issue.

- Use GitHub's **Report a vulnerability** button on the repository's Security tab, if it is shown.
- Otherwise, open an issue titled "Security contact request" with no details, and a maintainer will contact you privately.

Include what you found, how to reproduce it, and what an attacker could do with it. We aim to reply within 3 days. Only the `main` branch is supported.

## What is in scope

- Leaking secrets: API keys, environment values, or server internals in responses or logs.
- Prompt injection that changes a forecast, a verdict or a paper trade (documents must be treated as evidence, never as instructions).
- Bypassing the guardrails: advice-style wording, real-money actions, or hiding the education disclaimer.
- Cross-origin access beyond the configured `CORS_ORIGINS`.
- Tampering with the forecast ledger (it is append-only by design).

## How the code protects itself

| Risk | Control | Where |
| --- | --- | --- |
| Secret leakage | Keys are read from the environment only; `/health` reports whether a key is set, never its value. `.env` files are git-ignored. | `apps/api/app/core/config.py`, `.gitignore` |
| Internal errors reaching users | Only `ApiError` is rendered as `{detail, code}`; any other exception becomes a plain 500 with no stack trace. | `apps/api/app/core/errors.py` |
| Cross-origin calls | CORS allows only the origins listed in `CORS_ORIGINS` (default: the local Vite dev server). | `apps/api/app/main.py` |
| SQL injection | Every query uses bound parameters (`?`), never string formatting. | `apps/api/app/store/db.py` |
| Ledger tampering | Database triggers abort any `UPDATE` or `DELETE` on `forecast_versions`. | `apps/api/app/store/db.py` |
| Advice framing | Every response carries `X-Disclaimer: education-not-advice; paper-trades-only`; the UI footer is always visible. | `apps/api/app/main.py`, `apps/web/src/components/shell/GuardrailFooter.tsx` |
| Prompt injection | Untrusted text is scanned with rules before any LLM sees it (phase 3). | `apps/api/app/guardrails/` |
| Vulnerable dependencies | Python dependencies are pinned; npm uses lockfiles and `npm ci`; ruff's bandit rules (`S`) run in CI. | `apps/api/requirements*.txt`, `.github/workflows/ci.yml` |
