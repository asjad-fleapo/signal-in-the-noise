import { useEffect, useState } from "react";
import { apiGet } from "../api";
import type { MarketStrip } from "../types";

const POLL_MS = 60_000;

/** GET /api/market every 60 s. Keeps the last good value if a poll fails. */
export function useMarket() {
  const [data, setData] = useState<MarketStrip | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      apiGet<MarketStrip>("/api/market")
        .then((m) => alive && (setData(m), setError(null)))
        .catch((e: Error) => alive && setError(e.message));
    load();
    const id = setInterval(load, POLL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  return { data, error, loading: !data && !error };
}
