# CLAUDE.md: how to work in this repo

Signal in the Noise is a multi-agent AI research desk for first-time Indian investors, built for the promptwaves hackathon. It's a monorepo: `apps/api` (FastAPI + SQLite) and `apps/web` (React + Vite + TS + Tailwind 4), deployed on the Render free plan from `render.yaml`. **Every merge to `main` auto-deploys.**

## Where things are

- `README.md`, `CONTRIBUTING.md` and `docs/` (`architecture.md`, `api.md`, `testing.md`, `deploy.md`, `decisions/`): layout and conventions. Routers stay thin, then `app/services/<area>.py`, then domain packages. Tests mirror the source tree.
- `design/dost/` is the **source of truth** for screens and behaviour: `specs/NN-*.md` (each ends with "Done when"), `logic/*.md`, `api-contract.md`, `flows.md`. It's read-only: never edit `design/`.
- The build plan is GitHub issues; the roadmap and wave plan are in **#31** ("Dost build: roadmap").

## Working on an issue (the standard flow)

1. Read the issue fully, plus every file in its **Read first** list. Edit only the paths in its **Owns** list. Other sessions run in parallel on other issues, so touching files outside Owns causes conflicts.
2. Work on a branch `issue-<N>-<slug>` cut from the latest `origin/main`. In a fresh worktree, run `npm run setup` first.
3. Implement, and write **tests with the code**: pytest for the API, Vitest + React Testing Library for the web. Tests make no live network or LLM calls; use fixtures and fakes. Cover error and edge cases, not just the happy path.
4. **Test it for real:** `npm run check` (lint, types, tests with coverage gates, build) must pass locally. Also run the app (`npm run dev`) and check the feature works, at 1440×900 for UI.
5. Open a PR with `gh pr create`. The body says `Closes #<N>`, summarises the change, says how it was verified, and ticks the issue's Hack2Skill checklist.
6. **Merge without waiting for CI.** GitHub Actions is out of credits, so the local `npm run check` is the gate. Before merging: `git fetch origin && git rebase origin/main`, re-run `npm run check`, force-push the branch, then `gh pr merge <PR> --squash --delete-branch`. If the rebase conflicts in files outside your Owns list, stop and report instead of guessing.
7. Report back: PR link, merge commit, test count, anything deferred or left open.

## Quality bar (scored by the Hack2Skill AI evaluator on every submission)

Every change must hold up on all five:
- **Testing:** meaningful unit and endpoint tests; coverage gates stay green.
- **Code quality:** typed (mypy, TS strict), ruff and ESLint/Prettier clean with no blanket `noqa`/`eslint-disable`, small modules, docstrings, no dead code.
- **Security:** validate all input, treat every document and feed item as untrusted (scanner before any LLM), safe SQL, size/rate limits, no secrets in code (`.env` is git-ignored, `.env.example` documents keys).
- **Accessibility:** semantic HTML, full keyboard paths, visible focus, ARIA where needed, WCAG AA contrast, EN and HI strings for any UI text.
- **Problem-statement alignment:** serve the 8 requirements (research, debate + judge, probabilistic forecast, cite every claim, reject manipulation, risk-limited paper portfolio + stress test, plain-language/Hindi/voice, guardrails). Keep the "education, not advice" copy, paper-trades-only, and the **BACKTEST** label on any track-record number. Never show an invented live track record.

## Commits

End every commit message with:

```
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
```

End PR descriptions with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
