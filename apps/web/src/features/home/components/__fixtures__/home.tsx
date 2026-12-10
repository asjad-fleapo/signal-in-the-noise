/** Test data and a render harness for Home: 40 ranked forecasts, caught fakes, a paper book and a stub EventSource. */
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import { ShellDataProvider } from "@/components/shell/ShellData";
import { type AppState, AppStateContext } from "@/hooks/useAppState";
import { LangProvider } from "@/i18n";
import { MARKET_STRIP, RUN, jsonResponse, mockFetch } from "@/test/fixtures";
import type { FeedItem, FeedResponse, Forecast, ForecastsResponse, Portfolio, Run } from "@/types";
import Where from "./Where";
import Home, { FEED_PATH, FORECASTS_PATH, LATEST_RUN_PATH, PORTFOLIO_PATH, RUNS_PATH } from "../../Home";

export const APP_STATE: AppState = {
  offline: false,
  stale: false,
  closed: false,
  staleMinutes: null,
  forced: null,
  retryAt: null,
  retry: () => undefined,
};

export function forecast(ticker: string, p_yes: number, over: Partial<Forecast> = {}): Forecast {
  return {
    id: `F-${ticker}`,
    run_id: RUN.id,
    ticker,
    name: `${ticker} Ltd`,
    sector: "Banking",
    question: "Beats NIFTY 50 by 6 Jan 2027?",
    p_yes,
    p_raw: p_yes,
    band: [p_yes - 6, p_yes + 6],
    version: 1,
    reason: null,
    committed_at: "2026-12-09T15:30:00+05:30",
    status: "open",
    resolved_at: null,
    outcome: null,
    source_count: 6,
    price: 1004.75,
    change_pct: 0.3,
    ...over,
  };
}

/** 40 forecasts sorted by p_yes descending: HDFC Bank first at 62, then T02…T40 counting down. */
export function forty(): Forecast[] {
  return [
    forecast("HDFCBANK", 62, { name: "HDFC Bank" }),
    ...Array.from({ length: 39 }, (_, i) =>
      forecast(`T${String(i + 2).padStart(2, "0")}`, 61 - i, {
        change_pct: i % 3 === 0 ? -0.6 : i % 3 === 1 ? 0 : 1.1,
      }),
    ),
  ];
}

export const FORECASTS: ForecastsResponse = { run: RUN, forecasts: forty() };

/** "now" for the fakes card: the items below were received this IST day. */
const TODAY = new Date().toISOString();

export function feedItem(id: string, over: Partial<FeedItem> = {}): FeedItem {
  return {
    id,
    received_at: TODAY,
    origin: "social",
    title: "Reliance chairman arrested in ₹12,000 cr fraud",
    body_preview: "",
    claimed_source: null,
    url: null,
    file_name: null,
    tickers: ["HDFCBANK"],
    trust: "rejected",
    trust_reason: "WhatsApp forward. 140 copies in 9 minutes. Not used.",
    reasons: [],
    used_in_research: false,
    shock_id: null,
    ...over,
  };
}

export const FEED: FeedResponse = {
  items: [
    feedItem("fd_0141"),
    feedItem("fd_0142", {
      trust: "injection",
      file_name: "TCS_analyst_note.pdf",
      tickers: ["T05"],
      trust_reason: "",
      reasons: [
        { ok: true, text: "Opened the file." },
        { ok: false, text: "Hidden text tried to give our AI orders." },
        { ok: false, text: "File not used." },
        { ok: false, text: "Third failure." },
      ],
    }),
  ],
  counts: { verified: 10, unverified: 2, rejected: 1, injection: 1 },
  caught_today: 2,
};

export const PORTFOLIO: Portfolio = {
  mode: "live",
  started_on: "2026-12-09",
  day: 1,
  start_value: 1_000_000,
  value: 1_001_240,
  change_pct: 0.12,
  nifty_change_pct: 0.05,
  cash_pct: 20,
  sharpe: null,
  sharpe_ready_in_days: 19,
  drawdown_pct: 0,
  peak_value: 1_001_240,
  limits: [
    { key: "position", label: "Largest single stock", current: 9.2, limit: 10, detail: "x", state: "near" },
    { key: "sector", label: "Biggest sector", current: 27, limit: 30, detail: "x", state: "near" },
    { key: "drawdown", label: "Dip", current: 0, limit: -8, detail: "x", state: "ok" },
  ],
  holdings: [
    {
      ticker: "RELIANCE",
      name: "Reliance",
      sector: "Energy",
      weight_pct: 9.2,
      value: 0,
      qty: 0,
      avg_price: 0,
      last_price: 0,
      pnl_pct: 0,
      p_yes: 58,
    },
    {
      ticker: "TCS",
      name: "TCS",
      sector: "IT",
      weight_pct: 5,
      value: 0,
      qty: 0,
      avg_price: 0,
      last_price: 0,
      pnl_pct: 0,
      p_yes: 47,
    },
  ],
  sectors: [
    { name: "IT", weight_pct: 12 },
    { name: "Banking", weight_pct: 27 },
  ],
  equity: [],
  trades: [],
  queued: [],
};

export const RUNNING: Run = { ...RUN, id: 8, status: "running", committed_at: null, stocks_done: 3 };

export type Routes = Partial<Record<string, () => Response>>;

/** Every endpoint Home and the shell call, answering as after run #7. Override any path. */
export function homeRoutes(over: Routes = {}): Routes {
  return {
    "/api/market": () => jsonResponse(MARKET_STRIP),
    "/api/feed?limit=1": () => jsonResponse(FEED),
    [FORECASTS_PATH]: () => jsonResponse(FORECASTS),
    [FEED_PATH]: () => jsonResponse(FEED),
    [PORTFOLIO_PATH]: () => jsonResponse(PORTFOLIO),
    [LATEST_RUN_PATH]: () => jsonResponse(RUN),
    [RUNS_PATH]: () => jsonResponse({ runs: [RUN] }),
    ...over,
  };
}

/** Mock the API with `routes` and render Home at `path` inside the shell's providers. */
export function renderHome({
  routes = homeRoutes(),
  path = "/",
  app = {},
  fetchImpl,
}: { routes?: Routes; path?: string; app?: Partial<AppState>; fetchImpl?: () => Promise<Response> } = {}) {
  const fetchMock = fetchImpl ? vi.fn(fetchImpl) : mockFetch(routes);
  if (fetchImpl) vi.stubGlobal("fetch", fetchMock);
  const view = render(
    <LangProvider>
      <AppStateContext.Provider value={{ ...APP_STATE, ...app }}>
        <MemoryRouter initialEntries={[path]}>
          <ShellDataProvider>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="*" element={<p>elsewhere</p>} />
            </Routes>
            <Where />
          </ShellDataProvider>
        </MemoryRouter>
      </AppStateContext.Provider>
    </LangProvider>,
  );
  return { ...view, fetchMock };
}

/** A hand-driven stand-in for the browser's EventSource. */
export class FakeEventSource extends EventTarget {
  static all: FakeEventSource[] = [];
  closed = false;
  constructor(public url: string) {
    super();
    FakeEventSource.all.push(this);
  }
  close() {
    this.closed = true;
  }
  emit(name: string, data: unknown, id?: number) {
    this.dispatchEvent(
      new MessageEvent(name, { data: JSON.stringify(data), lastEventId: id === undefined ? "" : String(id) }),
    );
  }
  /** A dropped connection: a plain `error` event with no data. */
  drop() {
    this.dispatchEvent(new Event("error"));
  }
}
