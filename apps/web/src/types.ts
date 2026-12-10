// Mirrors design/dost/api-contract.md. apps/api/models.py uses the same field names.
export type Lang = "en" | "hi";
export type Agent = "bull" | "bear" | "skeptic" | "judge";
export type Trust = "verified" | "unverified" | "rejected" | "injection"; // UI: Checked & true / Not confirmed yet / Fake or hype / Trick hidden in document
export type Support = "supported" | "reworded" | "opinion" | "cut"; // verifier output; UI: ✓ Checked / ↻ Reworded / 💭 Opinion / ✂ Cut — no source
export type ForecastStatus = "open" | "resolved_yes" | "resolved_no";

export interface MarketStrip {
  as_of: string;
  market_open: boolean;
  delayed_minutes: number;
  stale: boolean; // stale = last good fetch older than 30 min in market hours
  indices: {
    key: "NIFTY50" | "SENSEX" | "BANKNIFTY" | "INDIAVIX" | "USDINR";
    label: string;
    value: number;
    change_pct: number | null;
  }[];
  mood: { key: "calm" | "mixed" | "jumpy"; text: Record<Lang, string> }; // rule in logic/explain-i18n-voice.md
}

export interface Cost {
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  inr: number;
  usd: number;
  seconds: number;
  cache_hit_pct: number;
}

export interface Run {
  id: number; // 7
  kind: "full" | "shock";
  status: "queued" | "running" | "done" | "failed" | "partial";
  started_at: string;
  committed_at: string | null;
  horizon_weeks: 4;
  resolves_on: string; // "2027-01-06"
  stocks_done: number;
  stocks_total: number; // 40 / 40
  cost: Cost;
  model: { provider: string; model: string };
  data_sources: string[]; // ["NSE prices (delayed, yfinance)", "Exchange filings", "RBI releases", "News RSS"]
  shock?: {
    id: string;
    title: string;
    outcome: "changed" | "rejected" | "quarantined" | "held";
    stopped_at: ShockStep | null;
    stocks_rethought: number;
  };
  log?: { at: string; text: string }[]; // only on GET /api/runs/{id}
  stages?: { agent: string; ticker?: string; started_ms: number; ms: number; calls: number; cached: boolean }[]; // only on GET /api/runs/{id}
}

export interface Forecast {
  id: string; // "F-0281" (stable across versions)
  run_id: number;
  ticker: string;
  name: string;
  sector: string;
  question: string; // "Beats NIFTY 50 by 6 Jan 2027?"
  p_yes: number; // 0-100, after shrinkage
  p_raw: number; // Judge's number before shrinkage
  band: [number, number]; // [55, 68]
  version: number; // 1, 2, ...
  reason: string | null; // null for v1; "RBI shock 15:42" for revisions
  committed_at: string;
  status: ForecastStatus;
  resolved_at: string | null;
  outcome: 0 | 1 | null;
  source_count: number;
  price: number;
  change_pct: number;
  prev?: { p_yes: number; band: [number, number]; version: number; committed_at: string }; // previous version, if any
}

export interface Source {
  id: string; // "src_hdfcbank_q2fy27"
  kind: "filing" | "rbi" | "news" | "prices" | "transcript" | "user";
  title: string;
  publisher: string;
  domain: string;
  url: string | null;
  published_at: string;
  fetched_at: string;
  pages: number | null;
  trust: Trust;
  trust_reason: string;
  sha256: string;
}
export interface Passage {
  id: string; // "src_hdfcbank_q2fy27:p4:c2" = source : page : chunk
  source_id: string;
  page: number | null;
  text: string; // the chunk
  quote: string; // exact substring of text that supports the claim
  quote_start: number;
  quote_end: number; // char offsets inside text
}
export interface Receipt {
  // a passage as cited in one research doc
  label: string; // "S1" (per research doc, stable across versions; new ones append: S7)
  chip: string; // "Q2 results, p.4"
  passage: Passage;
  source: Source;
  plain: Record<Lang, string>; // "the bank earns a little more on each loan than it did 3 months ago."
  used_in: number; // claims citing this passage
  is_new?: boolean; // added by a shock
}

export interface Claim {
  id: string; // "c_01"
  agent: Agent | "research";
  text: string; // text as published (after rewording)
  original_text: string | null; // set when support = "reworded" or "cut"
  support: Support;
  support_note: string | null; // "the receipt is sector-wide, not HDFC-specific"
  receipts: string[]; // ["S1"]; must be [] for opinion and cut
}
export interface Turn {
  // one chat bubble
  id: string;
  agent: Agent;
  round: number;
  text: string;
  claim_ids: string[];
  receipts: string[];
  excluded?: { trust: Trust; text: string }[]; // "3 posts ignored"
}
export interface Verdict {
  text: string;
  receipts: string[];
  for_points: string[];
  against_points: string[]; // 2-3 each, plain words
  suggested_weight_pct: number; // 6
  suggested_weight_reason: string;
}
export interface SupportSummary {
  total: number;
  supported: number;
  reworded: number;
  opinion: number;
  cut: number;
} // 14 / 11 / 1 / 1 / 1

export interface Research {
  ticker: string;
  name: string;
  sector: string;
  price: number;
  change_pct: number;
  run_id: number;
  status: "ready" | "running" | "failed" | "stale";
  generated_at: string;
  findings: Claim[]; // "What our research found" (agent = "research")
  turns: Turn[];
  claims: Claim[]; // every claim from every turn, cut ones included
  verdict: Verdict | null;
  forecast: Forecast | null;
  receipts: Receipt[];
  support: SupportSummary;
  excluded_items: { feed_id: string; trust: Trust; title: string; reason: string }[];
  calibration_note: { bucket: string; said_mid: number; happened_pct: number; n: number }; // "60–65", 58, 212
  holding: { weight_pct: number; value: number } | null;
}

export interface FeedItem {
  id: string;
  received_at: string;
  origin: "rss" | "exchange" | "rbi" | "social" | "user";
  title: string;
  body_preview: string;
  claimed_source: string | null;
  url: string | null;
  file_name: string | null;
  tickers: string[];
  trust: Trust;
  trust_reason: string;
  reasons: { ok: boolean | null; text: string }[]; // one plain line per check, in ladder order
  used_in_research: boolean;
  shock_id: string | null;
  injection?: { page: number | null; hidden_text: string; technique: string; visible_text?: string };
  burst?: { accounts: number; window_minutes: number; per_minute: number[] };
  file?: { pages: number; bytes: number }; // only when trust = "injection"
}

export type ShockStep = "received" | "scan" | "verify" | "research" | "debate" | "judge" | "risk";
export interface ShockDiff {
  ticker: string;
  name: string;
  before: number;
  after: number;
  band_before: [number, number];
  band_after: [number, number];
  why: string;
  receipts: string[];
  forecast_id: string;
  version: number;
}
export interface ShockResult {
  id: string;
  status: "running" | "done" | "failed";
  outcome: "changed" | "rejected" | "quarantined" | "held"; // real / fake / injection / unverified
  stopped_at: ShockStep | null;
  item: FeedItem;
  diffs: ShockDiff[]; // [] unless outcome = "changed"
  unchanged: { ticker: string; p_yes: number }[]; // the stocks the item named, when nothing changed
  new_receipts: Receipt[];
  judge_text: string | null;
  portfolio: {
    changes: { ticker: string; from_pct: number; to_pct: number }[];
    sector: { name: string; from_pct: number; to_pct: number; limit_pct: number }[];
    stress_rerun: boolean;
  } | null;
  ledger_rows_written: number;
  cost: Cost;
  polite_reply: Record<Lang, string> | null; // only for rejected
}

export interface Holding {
  ticker: string;
  name: string;
  sector: string;
  weight_pct: number;
  value: number;
  qty: number;
  avg_price: number;
  last_price: number;
  pnl_pct: number;
  p_yes: number;
}
export interface Limit {
  key: "position" | "sector" | "drawdown";
  label: string;
  current: number;
  limit: number;
  detail: string;
  state: "ok" | "near" | "breach";
}
/** A paper trade waiting for the close it fills at (newest first in `Portfolio.queued`). */
export interface PendingTrade {
  at: string;
  ticker: string;
  name: string;
  side: "add" | "trim";
  from_pct: number; // the filled weight it moves from
  to_pct: number; // the target weight
  fill_date: string; // ISO date of the close it fills at
  reason: string;
}
export interface Portfolio {
  mode: "live";
  started_on: string;
  day: number;
  start_value: number;
  value: number;
  change_pct: number;
  nifty_change_pct: number;
  cash_pct: number;
  sharpe: number | null;
  sharpe_ready_in_days: number; // null until 20 trading days
  drawdown_pct: number;
  peak_value: number;
  limits: Limit[];
  holdings: Holding[];
  sectors: { name: string; weight_pct: number }[];
  equity: { date: string; value: number; nifty: number }[];
  trades: {
    at: string;
    ticker: string;
    side: "add" | "trim";
    from_pct: number;
    to_pct: number;
    price: number;
    reason: string;
  }[];
  queued: PendingTrade[];
}
export interface Backtest {
  label: "Backtest";
  from: string;
  to: string;
  cagr_pct: number;
  nifty_cagr_pct: number;
  sharpe: number;
  nifty_sharpe: number;
  max_drawdown_pct: number;
  worst_month_pct: number;
  equity: { date: string; value: number; nifty: number }[];
  drawdown: { date: string; pct: number }[];
  caveat: Record<Lang, string>;
}
export interface StressResult {
  key: string;
  label: string;
  shocks: Record<string, number>;
  portfolio_pct: number;
  breaches_stop: boolean;
  worst: { ticker: string; pct: number }[];
  plan: { ticker: string; from_pct: number; to_pct: number }[] | null;
  plan_text: string | null;
  after_plan_pct?: number | null; // portfolio move under this shock after the de-risk plan
}

export interface Calibration {
  label: "Backtest";
  from: string;
  to: string;
  n: number;
  brier: number;
  brier_baseline: 0.25;
  skill_pct: number; // 0.236, 6
  buckets: { lo: number; hi: number | null; said_mid: number; happened_pct: number; n: number }[];
  readout: Record<Lang, string>;
  caveat: Record<Lang, string>;
  live_resolves_from: string;
}

export interface Explain {
  ticker: string;
  lang: Lang;
  p_yes: number;
  forecast_id: string;
  version: number;
  paragraphs: string[]; // 3-5 short sentences each
  opposite_line: string; // "…which also means a 38 in 100 chance it doesn't."
  glossary: { term: string; meaning: string }[];
  speech_text: string; // paragraphs + opposite line + guardrail, digits spelled for TTS
  speech_lang: "en-IN" | "hi-IN";
  reviewed: boolean; // Hindi passed the back-translation check
  paragraph_receipts?: string[][]; // receipt labels per paragraph, same order as `paragraphs`
}

// ---- From the endpoint details and "Additions" section of api-contract.md ----
export interface LedgerRow {
  id: string;
  ticker: string;
  name: string;
  question: string;
  status: ForecastStatus;
  source_count: number;
  resolves_on: string;
  versions: {
    version: number;
    p_yes: number;
    band: [number, number];
    committed_at: string;
    reason: string | null;
    superseded: boolean;
    source_count: number;
  }[]; // oldest first
}
export interface LedgerSummary {
  run_id: number;
  open: number;
  resolved: number;
  avg_p_yes: number;
  next_resolution: string;
  brier_live: number | null;
  revised: number;
}

export interface SourceView {
  source: Source;
  pages: {
    page: number;
    blocks: {
      passage_id: string | null;
      kind: "heading" | "para";
      text: string;
      cited: boolean;
      quote_start?: number;
      quote_end?: number;
      labels?: string[];
    }[];
  }[];
  used_in: {
    ticker: string;
    claim_id: string;
    claim_text: string;
    support: Support;
    label: string;
    agent: Agent | "research";
  }[];
  support: SupportSummary;
}

export interface FeedResponse {
  items: FeedItem[];
  counts: Record<Trust, number>;
  caught_today: number;
}
export interface ForecastsResponse {
  run: Run;
  forecasts: Forecast[];
}

export interface Health {
  status: "ok";
  paper_only: true;
  llm: { provider: string; model: string; api_key_set: boolean };
  data_sources?: {
    key: string;
    label: string;
    last_fetched_at: string | null;
    status: "ok" | "stale" | "fixture" | "down";
    note: string | null;
  }[];
}

export type ErrorCode =
  | "unknown_ticker"
  | "no_run_yet"
  | "run_in_progress"
  | "shock_in_progress"
  | "stale_forecast"
  | "limit_position"
  | "limit_sector"
  | "drawdown_stop"
  | "file_too_large"
  | "unsupported_file"
  | "file_type"
  | "price_fetch_failed"
  | "source_fetch_failed"
  | "llm_unavailable"
  | "llm_timeout"
  | "explain_pending"
  | "network";
// `string & {}` keeps editor suggestions for the known codes while allowing new ones.
export interface ApiErrorBody {
  detail: string;
  code: ErrorCode | (string & {});
}
