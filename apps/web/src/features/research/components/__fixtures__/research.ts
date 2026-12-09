/** A small Research doc for the Research screen's tests. Numbers are deliberately not the design's 62 / 14·11·1·1·1. */
import type { Calibration, Forecast, Portfolio, Receipt, Research, Verdict } from "@/types";
import { PORTFOLIO } from "@/test/fixtures";

const SOURCE = {
  id: "src_hdfcbank_q2fy27",
  kind: "filing",
  title: "HDFC Bank Q2 FY27 results",
  publisher: "HDFC Bank",
  domain: "bseindia.com",
  url: "https://www.bseindia.com/q2.pdf",
  published_at: "2026-10-17",
  fetched_at: "2026-12-09T09:00:00+05:30",
  pages: 8,
  trust: "verified",
  trust_reason: "Exchange filing",
  sha256: "abc",
} as const;

/** One receipt; the quote is cut out of `text` at the given offsets. */
export function receipt(label: string, text: string, quote: string, extra: Partial<Receipt> = {}): Receipt {
  const start = text.indexOf(quote);
  return {
    label,
    chip: `Q2 results, p.${label.slice(1)}`,
    passage: {
      id: `${SOURCE.id}:p${label.slice(1)}:c1`,
      source_id: SOURCE.id,
      page: Number(label.slice(1)),
      text,
      quote,
      quote_start: start,
      quote_end: start + quote.length,
    },
    source: { ...SOURCE },
    plain: { en: `Plain words for ${label}.`, hi: `${label} के आसान शब्द।` },
    used_in: 1,
    ...extra,
  };
}

export const S1_QUOTE = "Net interest margin stood at 3.46% on total assets.";
export const RECEIPTS: Receipt[] = [
  receipt("S1", `Highlights of the quarter. ${S1_QUOTE} Deposits grew 15%.`, S1_QUOTE),
  receipt("S2", "Gross bad loans were 1.11% of gross advances, down from 1.24%.", "1.11% of gross advances"),
  receipt("S3", "The capital adequacy ratio was 18.87%.", "capital adequacy ratio was 18.87%"),
];

export const VERDICT: Verdict = {
  text: "A small edge, not a strong one.",
  receipts: ["S2", "S3"],
  for_points: ["Profit is up.", "Fewer bad loans.", "Margin rose.", "A fourth point that is not shown."],
  against_points: ["Provisions rose."],
  suggested_weight_pct: 4,
  suggested_weight_reason: "57 in 100 is a modest edge.",
};

export const FORECAST: Forecast = {
  id: "F-0041",
  run_id: 4,
  ticker: "HDFCBANK",
  name: "HDFC Bank",
  sector: "Banking",
  question: "Beats NIFTY 50 by 6 Jan 2027?",
  p_yes: 57,
  p_raw: 61,
  band: [48, 66],
  version: 1,
  reason: null,
  committed_at: "2026-12-09T15:30:00+05:30",
  status: "open",
  resolved_at: null,
  outcome: null,
  source_count: 3,
  price: 866.5,
  change_pct: 0,
};

export const RESEARCH: Research = {
  ticker: "HDFCBANK",
  name: "HDFC Bank",
  sector: "Banking",
  price: 866.5,
  change_pct: -0.51,
  run_id: 4,
  status: "ready",
  generated_at: "2026-12-09T15:30:00+05:30",
  findings: [
    {
      id: "c_01",
      agent: "research",
      text: "Margin rose to 3.46%.",
      original_text: null,
      support: "supported",
      support_note: null,
      receipts: ["S1"],
    },
    {
      id: "c_02",
      agent: "research",
      text: "Across private banks, deposits grew faster.",
      original_text: "HDFC deposits are catching up",
      support: "reworded",
      support_note: "The receipt is about all private banks.",
      receipts: ["S2"],
    },
    {
      id: "c_03",
      agent: "research",
      text: "Rate rises hurt banks first.",
      original_text: null,
      support: "opinion",
      support_note: null,
      receipts: [],
    },
    {
      id: "c_04",
      agent: "research",
      text: "Gaining share in home loans.",
      original_text: "HDFC is gaining home-loan share",
      support: "cut",
      support_note: null,
      receipts: ["S3"],
    },
  ],
  turns: [
    { id: "t_01", agent: "bull", round: 1, text: "Margins are up.", claim_ids: ["c_05"], receipts: ["S1"] },
    { id: "t_02", agent: "bear", round: 1, text: "Bad loans are still there.", claim_ids: ["c_06"], receipts: ["S2"] },
    {
      id: "t_03",
      agent: "skeptic",
      round: 1,
      text: "Some posts were hype.",
      claim_ids: [],
      receipts: ["S3"],
      excluded: [
        { trust: "rejected", text: "40% rally soon" },
        { trust: "rejected", text: "sure thing" },
      ],
    },
  ],
  claims: [
    {
      id: "c_05",
      agent: "bull",
      text: "Margin is 3.46%.",
      original_text: null,
      support: "supported",
      support_note: null,
      receipts: ["S1"],
    },
    {
      id: "c_06",
      agent: "bear",
      text: "Bad loans 1.11%.",
      original_text: null,
      support: "supported",
      support_note: null,
      receipts: ["S2", "S1"],
    },
    {
      id: "c_07",
      agent: "skeptic",
      text: "Unsourced line.",
      original_text: null,
      support: "cut",
      support_note: null,
      receipts: [],
    },
  ],
  verdict: VERDICT,
  forecast: FORECAST,
  receipts: RECEIPTS,
  support: { total: 9, supported: 5, reworded: 1, opinion: 1, cut: 2 },
  excluded_items: [],
  calibration_note: { bucket: "55–60", said_mid: 58, happened_pct: 53.4, n: 140 },
  holding: null,
};

/** A book with Banking at 20% and no HDFC Bank. */
export const BOOK: Portfolio = {
  ...PORTFOLIO,
  cash_pct: 40,
  holdings: [],
  sectors: [{ name: "Banking", weight_pct: 20 }],
  limits: [{ key: "drawdown", label: "Dip", current: 0, limit: -8, detail: "", state: "ok" }],
};

export const CALIBRATION: Calibration = {
  label: "Backtest",
  from: "2024-01-02",
  to: "2026-10-06",
  n: 1480,
  brier: 0.2592,
  brier_baseline: 0.25,
  skill_pct: -4,
  buckets: [],
  readout: { en: "", hi: "" },
  caveat: { en: "", hi: "" },
  live_resolves_from: "2027-01-06",
};

/** The closest `<section>` around `el`; throws when there is none, so a test fails loudly. */
export function sectionOf(el: Element): HTMLElement {
  const section = el.closest("section");
  if (!section) throw new Error("no enclosing section");
  return section;
}
