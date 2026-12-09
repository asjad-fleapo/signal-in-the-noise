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
