# Deploy to Render

Both apps deploy from one Blueprint, [`render.yaml`](../render.yaml). Pushing to `main` triggers a deploy.

| Service | Type | Root | Build | Start |
| --- | --- | --- | --- | --- |
| `promptwars-api` | Python web service (free plan) | `apps/api` | `pip install -r requirements.txt` | `python -m scripts.snapshot seed` (fills an empty DB from the committed run snapshot), then `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; health check `/health` |
| `promptwars-web` | Static site | `apps/web` | `npm ci && npm run build` | serves `dist/`, rewriting every path to `/index.html` |

## First deploy

1. Push the repo to GitHub.
2. In Render, choose **New → Blueprint** and pick the repo. Render reads `render.yaml` and creates both services.
3. Fill in the values marked `sync: false`:
   - `VITE_API_URL` (web): the API's public URL, e.g. `https://promptwars-api.onrender.com`. It is entered by hand because a Blueprint `fromService` reference only exposes the API's private-network host, which a browser can't reach. Vite reads it at build time, so redeploy the site after changing it.
   - `CORS_ORIGINS` (api): the static site's URL.
   - `MESH_API_KEY` (api): the Mesh API router key (`rsk_…`). Every model call goes through the Mesh gateway ([ADR 0006](decisions/0006-mesh-api-gateway.md)).
   - `RUN_TRIGGER_TOKEN` (api): a long random secret, e.g. from `openssl rand -hex 24`. Only a request with this key in `X-Run-Token` can start a paid run. Leave it empty to lock runs completely. Keep it out of chats, screenshots and the repo.
   - `LLM_MODEL` / `LLM_MODEL_CHEAP` (api): only to override the default tier models.
   - `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` (api): only if you switch `LLM_PROVIDER` to `anthropic` or `openai`.
4. If you didn't know the URLs when you created the Blueprint, set them under each service's **Environment** tab and redeploy.

## Environment variables

| Variable | Service | Meaning |
| --- | --- | --- |
| `CORS_ORIGINS` | api | Comma-separated browser origins allowed to call the API (default `http://localhost:5173`) |
| `DB_PATH` | api | SQLite file (default `apps/api/var/dost.db`). The free plan has no disk, so it is empty after each deploy or restart and is re-seeded from `apps/api/snapshots/run-snapshot.json.gz` (see the README, "Keeping the run across redeploys"). |
| `LLM_PROVIDER` | api | `mesh` (default), `anthropic` or `openai` |
| `LLM_MODEL` | api | Strong-tier model ID (Judge, Skeptic). Default for `mesh`: `openai/gpt-4.1-mini`; other defaults are in `apps/api/app/core/config.py` |
| `LLM_MODEL_CHEAP` | api | Cheap-tier model ID (every other agent). Default for `mesh`: `openai/gpt-4.1-nano` |
| `RUN_BUDGET_INR` | api | Stop starting new stocks once a run's model spend crosses this many rupees (default 100) |
| `RUN_TRIGGER_TOKEN` | api | Secret needed in `X-Run-Token` to start a run (`POST /api/runs`). Unset means runs are locked (403 `runs_locked`) |
| `RUN_COOLDOWN_MIN` | api | Minutes between two full 40-stock runs (default 30; `0` switches it off) |
| `DAILY_SPEND_CAP_INR` | api | Model spend allowed per IST day, runs and Market Shock together, measured from `llm_calls` (default 150) |
| `SHOCK_LIVE_PER_IP_PER_HOUR` | api | Live (paid) Market Shock checks per client IP per hour (default 5). Repeats and replays are free |
| `SHOCK_LIVE_PER_DAY` | api | Live Market Shock checks per IST day, all clients together (default 20) |
| `MESH_API_KEY` | api | Mesh API router key. Server-side only: it never reaches the browser |
| `MESH_BASE_URL` | api | Mesh endpoint (default `https://api.meshapi.ai/v1`, https only) |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | api | Key for a direct provider, if `LLM_PROVIDER` is not `mesh` |
| `VITE_API_URL` | web | Public base URL of the API, read at build time |

Local values go in `apps/api/.env` and `apps/web/.env` (copied from the `.env.example` files by `npm run setup`; both are git-ignored).

### Checking the model key

With `MESH_API_KEY` in `apps/api/.env`, one tiny cheap-tier call proves the gateway works. It prints the model, tokens and ₹ cost, never the key, and writes to a throwaway database:

```sh
cd apps/api && ../../scripts/py scripts/llm_smoke.py            # add --tier strong for the Judge model
```

**Paid endpoints are guarded** ([API reference](api.md#paid-endpoints-the-spend-guard)). Starting a run needs `RUN_TRIGGER_TOKEN`; to start one from the deployed site, open `/?admin=1`, choose **Run again** and paste the key into the dialog (it is never stored). `DAILY_SPEND_CAP_INR` caps all model spend per day inside the app, and Market Shock's live checks are rate-limited per IP and per day.

**Set a spend cap on the key.** In the Mesh dashboard (app.meshapi.ai → API keys), give the `MESH_API_KEY` key a per-key spend cap. `RUN_BUDGET_INR` only stops a single run; the cap is the hard ceiling across every run, and once it is hit Mesh answers `402` and the API reports `llm_unavailable` ("spend limit").

Mesh model prices come from `GET https://api.meshapi.ai/v1/public/models` and are pinned in `apps/api/app/llm/cost.py`; re-check them before a full run.
