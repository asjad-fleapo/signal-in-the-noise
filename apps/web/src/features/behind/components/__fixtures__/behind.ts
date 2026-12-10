/** Contract-shaped `Run` and `/health` answers for the Behind-the-scenes tests (measured-looking, not real). */
import type { Cost, Run } from "@/types";
import type { DeclaredHealth } from "../DeclaredStack";
import type { Stage } from "../timeline";

export const COST: Cost = {
  llm_calls: 412,
  input_tokens: 3_100_000,
  output_tokens: 420_000,
  inr: 186,
  usd: 2.19,
  seconds: 400,
  cache_hit_pct: 61.4,
};

/** The spec's HDFCBANK sample (spec 19 §5 rule 8): 47.8 s of agent time, 41.0 s on the clock. */
export const HDFC_STAGES: Stage[] = [
  { agent: "research", ticker: "HDFCBANK", started_ms: 0, ms: 4_200, calls: 2, cached: true },
  { agent: "research", ticker: "HDFCBANK", started_ms: 4_200, ms: 7_600, calls: 1, cached: false },
  { agent: "bull", ticker: "HDFCBANK", started_ms: 11_800, ms: 6_800, calls: 1, cached: false },
  { agent: "bear", ticker: "HDFCBANK", started_ms: 11_800, ms: 7_600, calls: 1, cached: false },
  { agent: "skeptic", ticker: "HDFCBANK", started_ms: 19_400, ms: 5_500, calls: 1, cached: false },
  { agent: "verifier", ticker: "HDFCBANK", started_ms: 24_900, ms: 2_000, calls: 1, cached: true },
  { agent: "verifier", ticker: "HDFCBANK", started_ms: 26_900, ms: 4_400, calls: 1, cached: false },
  { agent: "judge", ticker: "HDFCBANK", started_ms: 31_300, ms: 4_800, calls: 1, cached: false },
  { agent: "explainer", ticker: "HDFCBANK", started_ms: 36_100, ms: 3_100, calls: 1, cached: false },
  { agent: "explainer", ticker: "HDFCBANK", started_ms: 39_200, ms: 1_800, calls: 1, cached: true },
];

export const TCS_STAGES: Stage[] = [
  { agent: "research", ticker: "TCS", started_ms: 0, ms: 9_000, calls: 2, cached: false },
  { agent: "bull", ticker: "TCS", started_ms: 9_000, ms: 6_000, calls: 2, cached: false },
  { agent: "bear", ticker: "TCS", started_ms: 9_000, ms: 6_000, calls: 2, cached: false },
  { agent: "judge", ticker: "TCS", started_ms: 15_000, ms: 4_000, calls: 1, cached: false },
];

export function run(over: Partial<Run> = {}): Run {
  return {
    id: 7,
    kind: "full",
    status: "done",
    started_at: "2026-12-09T15:23:20+05:30",
    committed_at: "2026-12-09T15:30:00+05:30",
    horizon_weeks: 4,
    resolves_on: "2027-01-06",
    stocks_done: 40,
    stocks_total: 40,
    cost: COST,
    model: { provider: "mesh", model: "openai/gpt-4.1-mini" },
    data_sources: [],
    ...over,
  };
}

export const FULL = run();

export const DETAIL = run({
  stages: [
    ...TCS_STAGES,
    ...HDFC_STAGES,
    { agent: "unknown", ticker: "TCS", started_ms: 0, ms: 1, calls: 0, cached: false },
  ],
  log: [
    { at: "2026-12-09T15:23:20+05:30", text: "Run started: 40 stocks, 4 at a time." },
    { at: "2026-12-09T15:23:21+05:30", text: "line 2" },
    { at: "2026-12-09T15:23:22+05:30", text: "line 3" },
    { at: "2026-12-09T15:23:23+05:30", text: "line 4" },
    { at: "2026-12-09T15:23:24+05:30", text: "line 5" },
    { at: "2026-12-09T15:23:25+05:30", text: "line 6" },
    { at: "2026-12-09T15:23:26+05:30", text: "line 7" },
    { at: "2026-12-09T15:30:00+05:30", text: "Run committed." },
  ],
});

function shock(
  id: number,
  shockId: string,
  title: string,
  outcome: NonNullable<Run["shock"]>["outcome"],
  cost: Partial<Cost>,
): Run {
  return run({
    id,
    kind: "shock",
    stocks_done: 0,
    stocks_total: 0,
    started_at: "2026-12-09T15:42:00+05:30",
    committed_at: "2026-12-09T15:42:38+05:30",
    cost: { ...COST, ...cost },
    shock: {
      id: shockId,
      title,
      outcome,
      stopped_at: outcome === "rejected" ? "verify" : outcome === "quarantined" ? "scan" : null,
      stocks_rethought: outcome === "changed" ? 4 : 0,
    },
  });
}

export const RATE_HIKE = shock(8, "shk_0003", "Rate hike", "changed", {
  llm_calls: 23,
  inr: 9.4,
  usd: 0.11,
  seconds: 38,
});
export const FAKE = shock(9, "shk_0004", "Fake claim", "rejected", { llm_calls: 3, inr: 0.6, usd: 0.01, seconds: 4.2 });
export const TRICK = shock(10, "shk_0005", "Trick PDF", "quarantined", {
  llm_calls: 0,
  input_tokens: 0,
  output_tokens: 0,
  inr: 0,
  usd: 0,
  seconds: 0.3,
});

/** GET /api/runs answers newest first. */
export const RUNS = { runs: [TRICK, FAKE, RATE_HIKE, FULL] };

export const HEALTH: DeclaredHealth = {
  status: "ok",
  paper_only: true,
  llm: { provider: "mesh", model: "openai/gpt-4.1-mini", model_cheap: "openai/gpt-4.1-nano", api_key_set: true },
  data_sources: [
    {
      key: "filings",
      label: "Exchange filings",
      last_fetched_at: null,
      status: "fixture",
      note: "Using the bundled snapshot",
    },
    {
      key: "prices",
      label: "NSE prices (delayed, yfinance)",
      last_fetched_at: "2026-12-09T10:00:00+00:00",
      status: "ok",
      note: null,
    },
    {
      key: "rbi",
      label: "RBI releases",
      last_fetched_at: "2026-12-09T10:11:00+00:00",
      status: "down",
      note: "RBI site did not answer",
    },
  ],
};
