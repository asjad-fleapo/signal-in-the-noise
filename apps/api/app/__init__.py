"""Signal in the Noise API: a FastAPI service for the Dost research desk.

Layers, outermost first (each may import only from the ones below it):

- `api/`       HTTP routers. Parse the request, call a service, return a contract model.
- `services/`  Use cases: caching, fallbacks, orchestration across data, store and domain.
- `agents/`, `citations/`, `guardrails/`, `portfolio/`, `explain/`  domain logic for later phases.
- `data/`      Adapters for outside data (yfinance) and the NSE calendar.
- `store/`     SQLite persistence, including the append-only forecast ledger.
- `domain/`    Pydantic models that mirror the web's types.ts (the API contract).
- `core/`      Settings and errors, used by every layer.

Entrypoint: `uvicorn app.main:app` (see render.yaml).
"""
