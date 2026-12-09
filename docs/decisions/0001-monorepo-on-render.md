# 0001: One repo, two apps, one Render Blueprint

**Status:** Accepted

**Context.** A two-day hackathon build with a Python data and agent backend and a React frontend, deployed for free, where judges need one link and one repository.

**Decision.** Keep both apps in one repository under `apps/api` (FastAPI) and `apps/web` (React + Vite), deployed by a single `render.yaml`: a Python web service and a static site. Root `package.json` scripts run both apps together (`npm run dev`, `npm run check`).

**Consequences.**
- The API contract (`apps/api/app/domain/models.py` and `apps/web/src/types.ts`) changes in one commit.
- `rootDir` in `render.yaml` scopes each service's build, so the two apps never share runtime dependencies.
- The free plan sleeps the API when idle; the first request after a pause is slow. The UI shows loading states instead of failing.
