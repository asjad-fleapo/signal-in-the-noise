/** Test data for the portfolio screens: the design book (spec 15 / 16 frames) in the contract shapes. */
import type { Backtest, Holding, Limit, PendingTrade, Portfolio, StressResult } from "@/types";

function holding(ticker: string, name: string, sector: string, weight_pct: number, p_yes: number): Holding {
  return {
    ticker,
    name,
    sector,
    weight_pct,
    p_yes,
    value: weight_pct * 10_000,
    qty: 1,
    avg_price: 1,
    last_price: 1,
    pnl_pct: 0,
  };
}

/** Fifteen holdings, 82% in stocks; with 18% cash the book is exactly 100%. */
export const HOLDINGS: Holding[] = [
  holding("RELIANCE", "Reliance", "Energy", 9.2, 58),
  holding("INFY", "Infosys", "IT", 8.1, 55),
  holding("ICICIBANK", "ICICI Bank", "Banking", 7.5, 59),
  holding("LT", "L&T", "Capital goods", 7.4, 56),
  holding("BHARTIARTL", "Bharti Airtel", "Telecom", 6.8, 61),
  holding("HDFCBANK", "HDFC Bank", "Banking", 6.0, 62),
  holding("SUNPHARMA", "Sun Pharma", "Pharma", 5.6, 52),
  holding("TCS", "TCS", "IT", 5.0, 47),
  holding("ITC", "ITC", "FMCG", 4.2, 44),
  holding("SBIN", "SBI", "Banking", 5.0, 57),
  holding("AXISBANK", "Axis Bank", "Banking", 4.5, 52),
  holding("KOTAKBANK", "Kotak Bank", "Banking", 3.7, 55),
  holding("MARUTI", "Maruti", "Auto", 3.0, 53),
  holding("ASIANPAINT", "Asian Paints", "Consumer", 3.0, 54),
  holding("HINDUNILVR", "HUL", "FMCG", 3.0, 56),
];

export const LIMITS: Limit[] = [
  { key: "position", label: "Largest single stock", current: 9.2, limit: 10, detail: "x", state: "near" },
  { key: "sector", label: "Biggest sector", current: 26.7, limit: 30, detail: "x", state: "ok" },
  { key: "drawdown", label: "Dip from the highest point", current: 0, limit: -8, detail: "x", state: "ok" },
];

export const BOOK: Portfolio = {
  mode: "live",
  started_on: "2026-12-09",
  day: 1,
  start_value: 1_000_000,
  value: 1_001_240,
  change_pct: 0.12,
  nifty_change_pct: 0.42,
  cash_pct: 18,
  sharpe: null,
  sharpe_ready_in_days: 19,
  drawdown_pct: 0,
  peak_value: 1_001_240,
  limits: LIMITS,
  holdings: HOLDINGS,
  sectors: [
    { name: "Banking", weight_pct: 26.7 },
    { name: "IT", weight_pct: 13.1 },
  ],
  equity: [],
  trades: [],
  queued: [],
};

export const BACKTEST: Backtest = {
  label: "Backtest",
  from: "2024-01-01",
  to: "2026-10-30",
  cagr_pct: 14.2,
  nifty_cagr_pct: 11.6,
  sharpe: 1.18,
  nifty_sharpe: 0.84,
  max_drawdown_pct: -7.2,
  worst_month_pct: -4.1,
  equity: [],
  drawdown: [
    { date: "2024-01-01", pct: 0 },
    { date: "2024-06-03", pct: -3.5 },
    { date: "2025-03-04", pct: -7.2 },
    { date: "2025-09-01", pct: -1.1 },
    { date: "2026-10-30", pct: -0.4 },
  ],
  caveat: { en: "Backtests can flatter. Treat these as an upper bound.", hi: "बैकटेस्ट असल से बेहतर दिख सकते हैं।" },
};

const inside = (key: string, label: string, pct: number): StressResult => ({
  key,
  label,
  shocks: {},
  portfolio_pct: pct,
  breaches_stop: false,
  worst: [
    { ticker: "SBIN", pct: -6.8 },
    { ticker: "AXISBANK", pct: -6.0 },
    { ticker: "HDFCBANK", pct: -5.5 },
  ],
  plan: null,
  plan_text: `${label}: the practice book would fall, inside the −8% stop, so the rule would do nothing.`,
  after_plan_pct: null,
});

export const NIFTY_10: StressResult = {
  key: "nifty_10",
  label: "Whole market −10%",
  shocks: { nifty_pct: -10 },
  portfolio_pct: -8.4,
  breaches_stop: true,
  worst: [
    { ticker: "SBIN", pct: -13.0 },
    { ticker: "AXISBANK", pct: -12.5 },
    { ticker: "LT", pct: -12.0 },
  ],
  plan: [
    { ticker: "SBIN", from_pct: 5.0, to_pct: 3.0 },
    { ticker: "AXISBANK", from_pct: 4.5, to_pct: 2.7 },
    { ticker: "LT", from_pct: 7.4, to_pct: 4.4 },
    { ticker: "ICICIBANK", from_pct: 7.5, to_pct: 4.5 },
    { ticker: "RELIANCE", from_pct: 9.2, to_pct: 7.0 },
    { ticker: "ITC", from_pct: 4.2, to_pct: 4.15 },
  ],
  plan_text: "Whole market −10%: the practice book would fall 8.4%, past the −8% stop.",
  after_plan_pct: -6.9,
};

export const STRESS = {
  as_of: "2026-12-09T15:30:00+05:30",
  results: [
    inside("repo_50", "Repo rate +50 bps", -3.1),
    NIFTY_10,
    inside("it_15", "IT sector −15%", -2.9),
    { ...inside("inr_5", "INR −5% against the dollar", 0.6), worst: [] },
  ],
};

export const CUSTOM: StressResult = {
  ...NIFTY_10,
  key: "custom",
  label: "NIFTY −5%",
  portfolio_pct: -4.2,
  breaches_stop: false,
  plan: null,
  after_plan_pct: null,
};

function pending(ticker: string, name: string, from_pct: number, to_pct: number, fill_date: string): PendingTrade {
  return {
    at: "2026-12-10T16:05:00+05:30",
    ticker,
    name,
    side: to_pct > from_pct ? "add" : "trim",
    from_pct,
    to_pct,
    fill_date,
    reason: "Your practice change.",
  };
}

/** Newest first, as the API sends them: a practice add on a stock not held, then a queued rebalance. */
export const QUEUED: PendingTrade[] = [
  pending("ITC", "ITC", 0, 3.8, "2026-12-11"),
  pending("HDFCBANK", "HDFC Bank", 6, 3, "2026-12-11"),
  pending("TCS", "Tata Consultancy Services", 3, 4.5, "2026-12-10"),
];
