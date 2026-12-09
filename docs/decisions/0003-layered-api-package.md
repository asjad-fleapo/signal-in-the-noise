# 0003: A layered `app` package for the API

**Status:** Accepted

**Context.** Several sessions build the API in parallel, phase by phase (pipeline, market shock, portfolio, explain). Flat modules at the root of `apps/api` made it unclear where new code belonged, and the first router mixed HTTP handling with caching and fallback logic.

**Decision.** All API code lives in one importable package, `app`, with layers that import only downwards: `api/` (thin routers) → `services/` (use cases) → domain packages (`agents/`, `citations/`, `guardrails/`, `portfolio/`, `explain/`) → `data/` and `store/` → `domain/` (contract models) and `core/` (settings, errors). `app/main.py` exposes a `create_app()` factory; the server runs `uvicorn app.main:app`. Tests mirror the package (`tests/api/`, `tests/services/`, …).

**Consequences.**
- Each new area is a router file, a service file and their tests. Routers are discovered by module (`app/api/__init__.py`), so adding one edits no shared file and parallel work rarely collides.
- Services are tested without HTTP, routers without real data; `create_app()` gives every test a fresh app.
- All configuration goes through `core/config.py`'s typed `Settings`, read once and cached; tests clear the cache when they change the environment.
