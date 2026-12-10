# API reference

The full contract, including endpoints planned for later phases, is [`design/dost/api-contract.md`](../design/dost/api-contract.md). This page lists what the API serves today. When the server is running, interactive docs are at `/docs` and the OpenAPI schema at `/openapi.json`.

## Conventions

- **Errors** always have the shape `{"detail": "plain sentence", "code": "machine_code"}` with a matching HTTP status. Clients branch on `code`, never on `detail`.
- **Disclaimer.** Every response, including errors, carries `X-Disclaimer: education-not-advice; paper-trades-only`. CORS exposes this header to the browser.
- **Times** are ISO 8601 in IST (`+05:30`). Probabilities are integers 0–100. Money is whole rupees.
- **CORS.** Only origins listed in `CORS_ORIGINS` may call the API from a browser.

## Endpoints

### `GET /health`

Liveness for Render's health check. Needs no network and no market data.

```json
{"status": "ok", "paper_only": true, "llm": {"provider": "anthropic", "model": "claude-sonnet-5-5", "api_key_set": true}}
```

`api_key_set` says whether the provider's key is configured; the key itself is never returned.

### `GET /api/market`

The top-bar index strip: NIFTY 50, SENSEX, BANK NIFTY, India VIX and USD/INR, with market status, data age and a mood line in English and Hindi.

```json
{
  "as_of": "2026-12-09T15:30:00+05:30",
  "market_open": false,
  "delayed_minutes": 0,
  "stale": false,
  "indices": [{"key": "NIFTY50", "label": "NIFTY 50", "value": 25963.35, "change_pct": 0.11}],
  "mood": {"key": "mixed", "text": {"en": "Markets are a bit unsettled today. …", "hi": "…"}}
}
```

| Behaviour | Detail |
| --- | --- |
| Cache | 60 s in market hours (09:15–15:30 IST on NSE trading days), 15 min otherwise |
| Delay | In market hours `delayed_minutes` is 15 (yfinance index quotes lag); `as_of` is the fetch time. Outside market hours `as_of` is the last 15:30 close. |
| `stale: true` | The fetch failed and this is the last good snapshot (from memory, or from SQLite after a restart), or in market hours the data is over 30 min old |
| `502 price_fetch_failed` | The fetch failed and nothing has ever been saved |

### `GET /prices/{ticker}?period=1mo`

Daily closes for one ticker (scaffold route). `ticker` is a yfinance symbol such as `RELIANCE.NS`; `period` is a yfinance period (`5d`, `1mo`, `3mo`, …).

```json
{"ticker": "RELIANCE.NS", "period": "1mo", "closes": [{"date": "2026-12-08", "close": 1234.5}]}
```

| Status | `code` | When |
| --- | --- | --- |
| 404 | `no_price_data` | yfinance returned no rows |
| 502 | `price_fetch_failed` | yfinance raised (network or parse error) |

## Paid endpoints: the spend guard

Two routes can start paid model calls on a Mesh key with a small spend cap, so both are guarded (`apps/api/app/services/spend_guard.py`, issue #70). Every ₹ figure is measured from `llm_calls`, never estimated. Refusals use the normal error shape; 429s also carry `Retry-After` (seconds).

### `POST /api/runs` (owner only)

Starts a research run: body `{}` for all 40 stocks, or `{"tickers": [...]}` to re-run some. 202 `{"run_id": n}`; follow it at `GET /api/runs/{id}/events`. Checks, in order:

| Status | `code` | When |
| --- | --- | --- |
| 403 | `runs_locked` | The server has no `RUN_TRIGGER_TOKEN` set: nobody can start a run (fail closed) |
| 401 | `run_token_required` | No `X-Run-Token` header |
| 403 | `run_token_invalid` | `X-Run-Token` does not match `RUN_TRIGGER_TOKEN` (compared in constant time) |
| 409 | `run_in_progress` | A run is already going |
| 429 | `run_cooldown` | A full (40-stock) run started less than `RUN_COOLDOWN_MIN` minutes ago. Small re-runs are not held |
| 429 | `daily_spend_cap` | Today's (IST) model spend, runs and Market Shock together, has reached `DAILY_SPEND_CAP_INR` |

The web app sends the key only from Home in admin mode (`/?admin=1`): the confirm dialog asks for it and never stores it. Everyone else sees the latest run.

### `POST /api/shock` (rate-limited live path)

Free and never limited: the same content again (200 "Already counted") and recorded replays. Only a live check, which calls the model, is limited:

| Status | `code` | When |
| --- | --- | --- |
| 429 | `shock_rate_limited` | This client IP ran `SHOCK_LIVE_PER_IP_PER_HOUR` live checks in the last hour, or `SHOCK_LIVE_PER_DAY` live checks ran today |
| 429 | `daily_spend_cap` | Today's model spend has reached `DAILY_SPEND_CAP_INR` |

A sample (preset) that hits a limit plays its recording instead, with the replay banner, so the demo keeps working. The client IP is the last `X-Forwarded-For` hop (added by Render's proxy, so a client cannot forge it), else the socket peer.
