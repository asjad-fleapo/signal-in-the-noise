import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiGet } from "@/lib/api";
import { useMarket } from "@/features/market/useMarket";
import type { FeedResponse, MarketStrip, Portfolio, Run } from "@/types";

interface ShellData {
  market: { data: MarketStrip | null; error: string | null; loading: boolean };
  lastRun: Run | null; // null until GET /api/runs/latest exists and a run is done (phase 1)
  portfolio: Portfolio | null; // null until GET /api/portfolio exists (phase 5)
  caughtToday: number | null; // from GET /api/feed?limit=1 (phase 3)
  loaded: boolean;
  refreshShell: () => void;
}

const Ctx = createContext<ShellData | null>(null);

/** Errors (404 no_run_yet, route not built yet, network) all mean "nothing to show": never a fake value. */
const orNull = <T,>(p: Promise<T>) => p.catch(() => null);

export function ShellDataProvider({ children }: { children: ReactNode }) {
  const market = useMarket();
  const [lastRun, setLastRun] = useState<Run | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [caughtToday, setCaughtToday] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);

  const refreshShell = useCallback(() => {
    void Promise.all([
      orNull(apiGet<Run>("/api/runs/latest")),
      orNull(apiGet<Portfolio>("/api/portfolio")),
      orNull(apiGet<FeedResponse>("/api/feed?limit=1")),
    ]).then(([run, pf, feed]) => {
      setLastRun(run);
      setPortfolio(pf);
      setCaughtToday(feed ? feed.caught_today : null);
      setLoaded(true);
    });
  }, []);

  useEffect(refreshShell, [refreshShell]);

  return (
    <Ctx.Provider value={{ market, lastRun, portfolio, caughtToday, loaded, refreshShell }}>{children}</Ctx.Provider>
  );
}

export function useShellData(): ShellData {
  const v = useContext(Ctx);
  if (!v) throw new Error("useShellData must be used inside <ShellDataProvider>");
  return v;
}
