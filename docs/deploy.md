# Deploy to Render

Both apps deploy from one Blueprint, [`render.yaml`](../render.yaml). Pushing to `main` triggers a deploy.

| Service | Type | Root | Build | Start |
| --- | --- | --- | --- | --- |
| `promptwars-api` | Python web service (free plan) | `apps/api` | `pip install -r requirements.txt` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health` |
| `promptwars-web` | Static site | `apps/web` | `npm ci && npm run build` | serves `dist/`, rewriting every path to `/index.html` |

## First deploy

1. Push the repo to GitHub.
2. In Render, choose **New → Blueprint** and pick the repo. Render reads `render.yaml` and creates both services.
3. Fill in the values marked `sync: false`:
   - `VITE_API_URL` (web): the API's public URL, e.g. `https://promptwars-api.onrender.com`. It is entered by hand because a Blueprint `fromService` reference only exposes the API's private-network host, which a browser can't reach. Vite reads it at build time, so redeploy the site after changing it.
   - `CORS_ORIGINS` (api): the static site's URL.
   - `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `LLM_MODEL` (api): as needed.
4. If you didn't know the URLs when you created the Blueprint, set them under each service's **Environment** tab and redeploy.

## Environment variables

| Variable | Service | Meaning |
| --- | --- | --- |
| `CORS_ORIGINS` | api | Comma-separated browser origins allowed to call the API (default `http://localhost:5173`) |
| `DB_PATH` | api | SQLite file (default `apps/api/var/dost.db`). Point it at a persistent disk, or the ledger is lost on redeploy. |
| `LLM_PROVIDER` | api | `anthropic` or `openai` |
| `LLM_MODEL` | api | Model ID (optional; defaults per provider are in `apps/api/app/core/config.py`) |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | api | Key for the chosen provider |
| `VITE_API_URL` | web | Public base URL of the API, read at build time |

Local values go in `apps/api/.env` and `apps/web/.env` (copied from the `.env.example` files by `npm run setup`; both are git-ignored).
