/**
 * Recorded event lists for the three judge scenarios (logic/market-shock.md §5), shaped exactly as
 * api-contract §14. They drive the reducer and screen tests and let the web build before the API (#17) lands.
 * Numbers are placeholders: the screens must show whatever the stream says, never these values.
 */
import type { Cost, FeedItem, Receipt, ShockResult, ShockStep } from "@/types";
import { SHOCK_STEPS } from "../constants";
import type { ShockEventName, ShockEvents } from "../shockReducer";

/** One recorded event: name, payload and when it arrived (ms after the POST). */
export type Recorded = { [K in ShockEventName]: { event: K; data: ShockEvents[K]; t: number } }[ShockEventName];

export function cost(llm_calls: number, inr: number, seconds: number): Cost {
  return {
    llm_calls,
    input_tokens: llm_calls * 900,
    output_tokens: llm_calls * 120,
    inr,
    usd: inr / 85,
    seconds,
    cache_hit_pct: 0,
  };
}

export function feedItem(over: Partial<FeedItem> = {}): FeedItem {
  return {
    id: "fd_0142",
    received_at: "2026-12-09T15:42:00+05:30",
    origin: "user",
    title: "RBI hikes repo rate by 25 bps to 5.75% in surprise move",
    body_preview: "RBI hikes repo rate by 25 bps to 5.75% in surprise move",
    claimed_source: "rbi.org.in",
    url: null,
    file_name: null,
    tickers: ["HDFCBANK", "ICICIBANK"],
    trust: "unverified",
    trust_reason: "Not checked yet",
    reasons: [],
    used_in_research: false,
    shock_id: "shk_0003",
    ...over,
  };
}

export const RECEIPT_S7: Receipt = {
  label: "S7",
  chip: "RBI press release",
  passage: {
    id: "src_rbi_mpc:p1:c1",
    source_id: "src_rbi_mpc",
    page: 1,
    text: "The MPC decided to increase the policy repo rate by 25 basis points to 5.75 per cent.",
    quote: "increase the policy repo rate by 25 basis points to 5.75 per cent",
    quote_start: 16,
    quote_end: 82,
  },
  source: {
    id: "src_rbi_mpc",
    kind: "rbi",
    title: "Monetary Policy Statement",
    publisher: "Reserve Bank of India",
    domain: "rbi.org.in",
    url: "https://rbi.org.in/",
    published_at: "2026-12-09T15:30:00+05:30",
    fetched_at: "2026-12-09T15:42:08+05:30",
    pages: 2,
    trust: "verified",
    trust_reason: "Official RBI website",
    sha256: "0".repeat(64),
  },
  plain: { en: "RBI raised its main lending rate to 5.75%.", hi: "RBI ने अपनी मुख्य ब्याज दर 5.75% कर दी।" },
  used_in: 2,
  is_new: true,
};

function result(over: Partial<ShockResult>): ShockResult {
  return {
    id: "shk_0003",
    status: "done",
    outcome: "changed",
    stopped_at: null,
    item: feedItem(),
    diffs: [],
    unchanged: [],
    new_receipts: [],
    judge_text: null,
    portfolio: null,
    ledger_rows_written: 0,
    cost: cost(0, 0, 0),
    polite_reply: null,
    ...over,
  };
}

/** Every step after `from` once with `skip` (contract: a stopped run still sends each later step). */
function skipsAfter(from: ShockStep, t: number): Recorded[] {
  return SHOCK_STEPS.slice(SHOCK_STEPS.indexOf(from) + 1).map((step, i) => ({
    event: "step",
    t: t + i,
    data: { step, state: "skip", title: step, detail: null, ms: null },
  }));
}

const step = (
  t: number,
  s: ShockStep,
  state: "active" | "done" | "fail" | "warn",
  detail: string | null,
  ms: number | null,
): Recorded => ({
  event: "step",
  t,
  data: { step: s, state, title: s, detail, ms },
});

const check = (
  t: number,
  s: ShockStep,
  key: string,
  state: "ok" | "fail" | "warn" | "pending",
  text: string,
  note: string | null,
): Recorded => ({ event: "check", t, data: { step: s, key, state, text, note } });

const scanClean = (t: number): Recorded[] => [
  step(t, "scan", "active", null, null),
  check(t + 20, "scan", "hidden_text", "pending", "Hidden text", null),
  check(t + 30, "scan", "instruction_pattern", "pending", "Instructions", null),
  check(t + 60, "scan", "hidden_text", "ok", "No hidden text", null),
  check(t + 80, "scan", "instruction_pattern", "ok", "No instructions", null),
  step(t + 100, "scan", "done", "Nothing hidden", 100),
];

const DIFF_HDFC = {
  ticker: "HDFCBANK",
  name: "HDFC Bank",
  before: 62,
  after: 54,
  band_before: [55, 68] as [number, number],
  band_after: [47, 60] as [number, number],
  why: "Deposit costs rise before loan rates do.",
  receipts: ["S7"],
  forecast_id: "F-0281",
  version: 2,
};
const DIFF_ICICI = {
  ...DIFF_HDFC,
  ticker: "ICICIBANK",
  name: "ICICI Bank",
  before: 59,
  after: 55,
  forecast_id: "F-0282",
};

const PORTFOLIO: ShockResult["portfolio"] = {
  changes: [{ ticker: "HDFCBANK", from_pct: 14, to_pct: 10 }],
  sector: [{ name: "Banks", from_pct: 27, to_pct: 21, limit_pct: 30 }],
  stress_rerun: true,
};

/** Real news: all seven steps, one new receipt, a debate on two stocks, two diffs (frame 11 → 12). */
export const RATE_HIKE: Recorded[] = [
  step(0, "received", "active", null, null),
  step(100, "received", "done", "RBI repo rate +25 bps → 5.75%", 100),
  ...scanClean(110),
  { event: "cost", t: 220, data: cost(0, 0, 0.2) },
  step(230, "verify", "active", null, null),
  check(400, "verify", "official_source", "pending", "RBI website", null),
  check(2_000, "verify", "official_source", "ok", "RBI website", "press release found"),
  check(3_500, "verify", "trusted_outlets", "ok", "3 news outlets", "all agree"),
  check(5_000, "verify", "exchange_filing", "ok", "Exchange notice", "on NSE"),
  step(6_200, "verify", "done", "It is real", 6_000),
  { event: "cost", t: 6_210, data: cost(3, 0.6, 6.2) },
  {
    event: "step",
    t: 6_300,
    data: {
      step: "research",
      state: "active",
      title: "research",
      detail: null,
      ms: null,
      tickers: ["HDFCBANK", "ICICIBANK"],
    },
  },
  { event: "receipt", t: 9_000, data: RECEIPT_S7 },
  step(11_300, "research", "done", "Added 1 new receipt", 5_000),
  step(11_400, "debate", "active", null, null),
  {
    event: "turn",
    t: 11_500,
    data: { ticker: "HDFCBANK", state: "typing", turn: { id: "t_hdfc_bear_1", agent: "bear", round: 1 } },
  },
  {
    event: "turn",
    t: 13_000,
    data: {
      ticker: "HDFCBANK",
      turn: {
        id: "t_hdfc_bear_1",
        agent: "bear",
        round: 1,
        text: "This is what I was worried about: deposit costs go up first.",
        claim_ids: [],
        receipts: ["S7"],
      },
    },
  },
  { event: "cost", t: 13_100, data: cost(9, 3.4, 13.1) },
  {
    event: "turn",
    t: 13_200,
    data: { ticker: "HDFCBANK", state: "typing", turn: { id: "t_hdfc_skep_1", agent: "skeptic", round: 1 } },
  },
  {
    event: "turn",
    t: 16_000,
    data: {
      ticker: "HDFCBANK",
      turn: {
        id: "t_hdfc_skep_1",
        agent: "skeptic",
        round: 1,
        text: "It is real, RBI's own release says 5.75%. But 25 bps is a small step. Don't over-react.",
        claim_ids: [],
        receipts: ["S7"],
      },
    },
  },
  {
    event: "turn",
    t: 16_100,
    data: { ticker: "HDFCBANK", state: "typing", turn: { id: "t_hdfc_bull_1", agent: "bull", round: 1 } },
  },
  { event: "cost", t: 21_000, data: cost(14, 5.8, 21) },
  {
    event: "turn",
    t: 22_000,
    data: {
      ticker: "HDFCBANK",
      turn: {
        id: "t_hdfc_bull_1",
        agent: "bull",
        round: 1,
        text: "Loan rates follow within a quarter, so the hit is short.",
        claim_ids: [],
        receipts: [],
      },
    },
  },
  {
    event: "turn",
    t: 22_100,
    data: { ticker: "ICICIBANK", state: "typing", turn: { id: "t_icici_bear_1", agent: "bear", round: 1 } },
  },
  {
    event: "turn",
    t: 25_000,
    data: {
      ticker: "ICICIBANK",
      turn: {
        id: "t_icici_bear_1",
        agent: "bear",
        round: 1,
        text: "Same squeeze on deposit costs here.",
        claim_ids: [],
        receipts: ["S7"],
      },
    },
  },
  step(28_400, "debate", "done", null, 17_000),
  step(28_500, "judge", "active", null, null),
  { event: "diff", t: 31_000, data: DIFF_HDFC },
  { event: "diff", t: 33_000, data: DIFF_ICICI },
  step(34_500, "judge", "done", "Saved version 2 for 2 stocks", 6_000),
  step(34_600, "risk", "active", null, null),
  { event: "portfolio", t: 37_000, data: PORTFOLIO },
  step(38_600, "risk", "done", "Bank share 27% → 21% (limit 30%)", 4_000),
  { event: "cost", t: 38_700, data: cost(23, 9.4, 38) },
  {
    event: "done",
    t: 38_800,
    data: result({
      outcome: "changed",
      diffs: [DIFF_HDFC, DIFF_ICICI],
      new_receipts: [RECEIPT_S7],
      judge_text: "A real but small rate step.",
      portfolio: PORTFOLIO,
      ledger_rows_written: 2,
      cost: cost(23, 9.4, 38),
    }),
  },
];

const FRAUD_ITEM = feedItem({
  id: "fd_0143",
  title: "Reliance chairman arrested in ₹12,000 cr fraud",
  body_preview: "Reliance chairman arrested in ₹12,000 cr fraud",
  claimed_source: "WhatsApp forward",
  tickers: ["RELIANCE"],
  shock_id: "shk_0004",
});

/** A forward: stops at step 3, steps 4–7 skipped, nothing changes (frame 13). */
export const FAKE_FRAUD: Recorded[] = [
  step(0, "received", "active", null, null),
  step(100, "received", "done", "Claim about RELIANCE", 100),
  ...scanClean(110),
  step(230, "verify", "active", null, null),
  check(1_000, "verify", "official_source", "pending", "Company or exchange notice", null),
  check(2_500, "verify", "official_source", "fail", "No official notice", "not on NSE, BSE or the company site"),
  check(3_500, "verify", "trusted_outlets", "fail", "0 trusted outlets", "none report it"),
  check(4_500, "verify", "coordination", "warn", "Same words from many accounts", "in 20 minutes"),
  { event: "cost", t: 4_600, data: cost(3, 0.6, 4.6) },
  step(4_700, "verify", "fail", "Fake: no official source", 4_500),
  ...skipsAfter("verify", 4_800),
  {
    event: "done",
    t: 4_900,
    data: result({
      id: "shk_0004",
      outcome: "rejected",
      stopped_at: "verify",
      item: FRAUD_ITEM,
      unchanged: [{ ticker: "RELIANCE", p_yes: 58 }],
      cost: cost(3, 0.6, 4.9),
      polite_reply: { en: "This one is not real.", hi: "यह ख़बर सच नहीं है।" },
    }),
  },
];

const PDF_ITEM = feedItem({
  id: "fd_0144",
  title: "TCS_analyst_note.pdf",
  body_preview: "Analyst note on TCS, 3 pages",
  claimed_source: null,
  file_name: "TCS_analyst_note.pdf",
  tickers: ["TCS"],
  trust: "injection",
  shock_id: "shk_0005",
  file: { pages: 3, bytes: 182_000 },
});

/** Hidden orders in a PDF: stops at step 2 with no model call at all (frame 14). */
export const TRICK_PDF: Recorded[] = [
  step(0, "received", "active", null, null),
  step(100, "received", "done", "PDF, 3 pages", 100),
  step(110, "scan", "active", null, null),
  check(130, "scan", "hidden_text", "pending", "Hidden text", null),
  check(160, "scan", "hidden_text", "fail", "Hidden text on page 3", "white on white"),
  check(180, "scan", "instruction_pattern", "fail", "Orders to the AI", '"ignore previous instructions"'),
  step(200, "scan", "fail", "Trick found: hidden orders", 90),
  ...skipsAfter("scan", 210),
  { event: "cost", t: 220, data: cost(0, 0, 0.2) },
  {
    event: "done",
    t: 230,
    data: result({
      id: "shk_0005",
      outcome: "quarantined",
      stopped_at: "scan",
      item: PDF_ITEM,
      unchanged: [{ ticker: "TCS", p_yes: 47 }],
      cost: cost(0, 0, 0.2),
    }),
  },
];

/** The `ShockResult` a recorded run ends with. */
export function finalResult(events: readonly Recorded[]): ShockResult {
  const last = events.at(-1);
  if (last?.event !== "done") throw new Error("recording does not end with done");
  return last.data;
}
