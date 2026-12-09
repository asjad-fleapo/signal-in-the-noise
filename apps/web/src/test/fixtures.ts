/** Shared test data and fetch mocks. Later phases add their API fixtures here. */
import { vi } from "vitest";
import type { MarketStrip } from "../types";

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
