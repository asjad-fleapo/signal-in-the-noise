import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import type { MarketStrip } from "@/types";

/** How often the strip refreshes. The API caches for 60 s in market hours, so polling faster gains nothing. */
export const POLL_MS = 60_000;

export interface MarketState {
  data: MarketStrip | null;
  error: string | null;
  loading: boolean;
}

/** GET /api/market every 60 s. Keeps the last good value if a poll fails. */
export function useMarket(): MarketState {
  const [data, setData] = useState<MarketStrip | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const strip = await apiGet<MarketStrip>("/api/market");
        if (!alive) return;
        setData(strip);
        setError(null);
      } catch (e: unknown) {
        if (alive) setError(e instanceof Error ? e.message : String(e));
      }
    };
    void load();
    const id = setInterval(() => void load(), POLL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  return { data, error, loading: !data && !error };
}
