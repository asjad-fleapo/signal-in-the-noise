/** Shared test data and fetch mocks. Later phases add their API fixtures here. */
import { vi } from "vitest";
import type { FeedResponse, MarketStrip, Portfolio, Run } from "@/types";

export const MARKET_STRIP: MarketStrip = {
  as_of: "2026-12-09T10:00:00Z", // 15:30 IST
  market_open: false,
  delayed_minutes: 0,
  stale: false,
  indices: [
    { key: "NIFTY50", label: "NIFTY 50", value: 26142.35, change_pct: 0.42 },
    { key: "SENSEX", label: "SENSEX", value: 85960.1, change_pct: -0.21 },
    { key: "INDIAVIX", label: "INDIA VIX", value: 12.4, change_pct: -1.1 },
  ],
  mood: { key: "calm", text: { en: "Markets are calm today.", hi: "आज बाज़ार शांत है।" } },
};

export const RUN: Run = {
  id: 7,
  kind: "full",
  status: "done",
  started_at: "2026-12-09T09:30:00+05:30",
  committed_at: "2026-12-09T09:36:40+05:30",
  horizon_weeks: 4,
  resolves_on: "2027-01-06",
  stocks_done: 40,
  stocks_total: 40,
  cost: { llm_calls: 210, input_tokens: 0, output_tokens: 0, inr: 186, usd: 2.2, seconds: 400, cache_hit_pct: 0 },
  model: { provider: "anthropic", model: "claude" },
  data_sources: [],
};

export const PORTFOLIO: Portfolio = {
  mode: "live",
  started_on: "2026-12-07",
  day: 3,
  start_value: 1_000_000,
  value: 1_001_240,
  change_pct: 0.12,
  nifty_change_pct: 0.05,
  cash_pct: 20,
  sharpe: null,
  sharpe_ready_in_days: 17,
  drawdown_pct: 0,
  peak_value: 1_001_240,
  limits: [],
  holdings: [],
  sectors: [],
  equity: [],
  trades: [],
  queued: [],
};

export const FEED: FeedResponse = {
  items: [],
  counts: { verified: 4, unverified: 1, rejected: 2, injection: 1 },
  caught_today: 3,
};

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** Stub global fetch with a router: path → response. Unknown paths get a 404 in the contract shape. */
export function mockFetch(routes: Partial<Record<string, () => Response>>) {
  const fn = vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const path = new URL(url).pathname + new URL(url).search;
    const route = routes[path];
    return Promise.resolve(route ? route() : jsonResponse({ detail: "Not Found", code: "not_found" }, 404));
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
