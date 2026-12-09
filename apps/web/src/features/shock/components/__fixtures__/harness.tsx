/** Render Market Shock pieces inside the providers the shell gives them: language, router and app state. */
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { type AppState, AppStateContext } from "@/hooks/useAppState";
import { LangProvider } from "@/i18n";
import type { Forecast, ForecastsResponse, Run } from "@/types";
import { RUN } from "@/test/fixtures";
import Shock from "../../Shock";
import Where from "./Where";

export const APP_STATE: AppState = {
  offline: false,
  stale: false,
  closed: false,
  staleMinutes: null,
  forced: null,
  retryAt: null,
  retry: () => undefined,
};

interface Options {
  state?: unknown;
  app?: Partial<AppState>;
}

/** The Market Shock page at `path`, as routes.tsx mounts it. */
export function renderShock(path: string, { state, app }: Options = {}) {
  return render(
    <LangProvider>
      <AppStateContext.Provider value={{ ...APP_STATE, ...app }}>
        <MemoryRouter
          initialEntries={[
            { pathname: path.split("?")[0], search: path.includes("?") ? `?${path.split("?")[1]}` : "", state },
          ]}
        >
          <Routes>
            <Route path="/shock" element={<Shock />} />
            <Route path="/shock/:shockId" element={<Shock />} />
            <Route path="*" element={<p>elsewhere</p>} />
          </Routes>
          <Where />
        </MemoryRouter>
      </AppStateContext.Provider>
    </LangProvider>,
  );
}

/** Any component that needs the language and a router. */
export function renderUi(ui: ReactElement) {
  return render(
    <LangProvider>
      <MemoryRouter>{ui}</MemoryRouter>
    </LangProvider>,
  );
}

export function forecast(ticker: string, p_yes: number, over: Partial<Forecast> = {}): Forecast {
  return {
    id: `F-${ticker}`,
    run_id: 7,
    ticker,
    name: `${ticker} Ltd`,
    sector: ticker === "TCS" ? "IT" : "Bank",
    question: "Beats NIFTY 50 by 6 Jan 2027?",
    p_yes,
    p_raw: p_yes,
    band: [p_yes - 6, p_yes + 6],
    version: 1,
    reason: null,
    committed_at: "2026-12-09T09:36:40+05:30",
    status: "open",
    resolved_at: null,
    outcome: null,
    source_count: 6,
    price: 1000,
    change_pct: 0.4,
    ...over,
  };
}

export const FORECASTS: ForecastsResponse = {
  run: RUN,
  forecasts: [forecast("HDFCBANK", 62), forecast("ICICIBANK", 59), forecast("RELIANCE", 58), forecast("TCS", 47)],
};

export const SHOCK_RUN: Run = {
  ...RUN,
  id: 8,
  kind: "shock",
  cost: { llm_calls: 23, input_tokens: 0, output_tokens: 0, inr: 9.4, usd: 0.11, seconds: 38, cache_hit_pct: 0 },
};
