/**
 * Typed `Explain`, `Research` and `ForecastsResponse` fixtures for the HDFC Bank card, from the brief's text
 * (specs 17-18 §7). Used by the tests, and by the dev-only `?fixture=1` mode until the Explainer API (#19) lands.
 * The numbers are design placeholders: production never renders this file.
 */
import type { Explain, Forecast, ForecastsResponse, Receipt, Research, Run } from "@/types";

export const EXPLAIN_EN: Explain = {
  ticker: "HDFCBANK",
  lang: "en",
  p_yes: 62,
  forecast_id: "F-0281",
  version: 1,
  paragraphs: [
    "Think of HDFC Bank as a big money shop. It's earning a bit more on every loan, and fewer people are failing to repay. That's good.",
    "The risk: if RBI raises interest rates, the bank pays more on deposits before it can charge more on loans.",
  ],
  opposite_line:
    "Our AI team thinks there's a 62 in 100 chance it does better than the overall market over the next 4 weeks, which also means a 38 in 100 chance it doesn't.",
  glossary: [
    { term: "Net interest margin", meaning: "What the bank earns on loans minus what it pays on deposits." },
    { term: "NPA", meaning: "Loans not being repaid." },
    { term: "Beat the Nifty", meaning: "Do better than India's top-50 index." },
  ],
  speech_text:
    "Think of H D F C Bank as a big money shop. It's earning a bit more on every loan, and fewer people are failing to repay. That's good. " +
    "The risk: if R B I raises interest rates, the bank pays more on deposits before it can charge more on loans. " +
    "Our AI team thinks there's a 62 in 100 chance it does better than the overall market over the next 4 weeks, which also means a 38 in 100 chance it doesn't. " +
    "This is for learning, not a tip. This is education, not investment advice. These are practice trades only.",
  speech_lang: "en-IN",
  reviewed: true,
  paragraph_receipts: [["S1", "S2"], []],
};

export const EXPLAIN_HI: Explain = {
  ...EXPLAIN_EN,
  lang: "hi",
  paragraphs: [
    "HDFC बैंक को एक बड़ी पैसों की दुकान समझिए। हर लोन पर इसकी कमाई थोड़ी बढ़ी है, और कम लोग कर्ज़ चुकाने में चूक रहे हैं। यह अच्छी बात है।",
    "जोखिम: अगर RBI ब्याज दरें बढ़ाता है, तो बैंक को जमा पर ज़्यादा ब्याज देना पड़ता है।",
  ],
  opposite_line:
    "हमारी AI टीम के अनुसार अगले 4 हफ़्तों में इसके बाज़ार से बेहतर करने की संभावना 100 में 62 है, यानी 100 में 38 बार ऐसा नहीं भी हो सकता।",
  glossary: [
    { term: "नेट इंटरेस्ट मार्जिन", meaning: "बैंक लोन पर जो कमाता है और जमा पर जो देता है, उसका फ़र्क़।" },
    { term: "NPA", meaning: "ऐसे कर्ज़ जो लौटाए नहीं जा रहे।" },
    { term: "निफ्टी को हराना", meaning: "भारत की 50 बड़ी कंपनियों के सूचकांक से बेहतर करना।" },
  ],
  speech_text:
    "एच डी एफ़ सी बैंक को एक बड़ी पैसों की दुकान समझिए। हर लोन पर इसकी कमाई थोड़ी बढ़ी है, और कम लोग कर्ज़ चुकाने में चूक रहे हैं। यह अच्छी बात है। " +
    "जोखिम: अगर आर बी आई ब्याज दरें बढ़ाता है, तो बैंक को जमा पर ज़्यादा ब्याज देना पड़ता है। " +
    "हमारी AI टीम के अनुसार अगले 4 हफ़्तों में इसके बाज़ार से बेहतर करने की संभावना 100 में 62 है, यानी 100 में 38 बार ऐसा नहीं भी हो सकता। " +
    "यह सीखने के लिए है, कोई टिप नहीं। यह शिक्षा के लिए है, निवेश की सलाह नहीं। ये सिर्फ़ अभ्यास के सौदे हैं।",
  speech_lang: "hi-IN",
};

export const RUN_FIXTURE: Run = {
  id: 7,
  kind: "full",
  status: "done",
  started_at: "2026-12-09T09:50:00Z",
  committed_at: "2026-12-09T10:00:00Z",
  horizon_weeks: 4,
  resolves_on: "2027-01-06",
  stocks_done: 40,
  stocks_total: 40,
  cost: { llm_calls: 0, input_tokens: 0, output_tokens: 0, inr: 0, usd: 0, seconds: 0, cache_hit_pct: 0 },
  model: { provider: "fixture", model: "fixture" },
  data_sources: [],
};

function forecast(id: string, ticker: string, name: string, sector: string, p: number): Forecast {
  return {
    id,
    run_id: 7,
    ticker,
    name,
    sector,
    question: "Beats NIFTY 50 by 6 Jan 2027?",
    p_yes: p,
    p_raw: p,
    band: [p - 7, p + 6],
    version: 1,
    reason: null,
    committed_at: "2026-12-09T10:00:00Z",
    status: "open",
    resolved_at: null,
    outcome: null,
    source_count: 5,
    price: 1004.75,
    change_pct: 0.3,
  };
}

export const FORECAST_HDFC = /* @__PURE__ */ forecast("F-0281", "HDFCBANK", "HDFC Bank", "Banking", 62);

export const FORECASTS: ForecastsResponse = {
  run: RUN_FIXTURE,
  forecasts: [
    FORECAST_HDFC,
    /* @__PURE__ */ forecast("F-0282", "BHARTIARTL", "Bharti Airtel", "Telecom", 61),
    /* @__PURE__ */ forecast("F-0283", "ICICIBANK", "ICICI Bank", "Banking", 59),
    /* @__PURE__ */ forecast("F-0284", "RELIANCE", "Reliance", "Energy", 58),
    /* @__PURE__ */ forecast("F-0285", "INFY", "Infosys", "IT", 52),
    /* @__PURE__ */ forecast("F-0286", "TCS", "TCS", "IT", 47),
  ],
};

function receipt(label: string, chip: string, page: number): Receipt {
  return {
    label,
    chip,
    passage: {
      id: `src_hdfcbank_q2fy27:p${page}:c1`,
      source_id: "src_hdfcbank_q2fy27",
      page,
      text: "fixture passage",
      quote: "fixture",
      quote_start: 0,
      quote_end: 7,
    },
    source: {
      id: "src_hdfcbank_q2fy27",
      kind: "filing",
      title: "Q2 FY27 results",
      publisher: "HDFC Bank",
      domain: "nseindia.com",
      url: null,
      published_at: "2026-10-18T10:00:00Z",
      fetched_at: "2026-12-09T09:00:00Z",
      pages: 12,
      trust: "verified",
      trust_reason: "exchange filing",
      sha256: "0".repeat(64),
    },
    plain: { en: "fixture", hi: "fixture" },
    used_in: 1,
  };
}

export const RESEARCH: Research = {
  ticker: "HDFCBANK",
  name: "HDFC Bank",
  sector: "Banking",
  price: 1004.75,
  change_pct: 0.3,
  run_id: 7,
  status: "ready",
  generated_at: "2026-12-09T10:00:00Z",
  findings: [],
  turns: [],
  claims: [],
  verdict: {
    text: "fixture verdict",
    receipts: ["S1", "S2"],
    for_points: [],
    against_points: [],
    suggested_weight_pct: 6,
    suggested_weight_reason: "fixture",
  },
  forecast: FORECAST_HDFC,
  receipts: [/* @__PURE__ */ receipt("S1", "Q2 results, p.4", 4), /* @__PURE__ */ receipt("S2", "Q2 results, p.7", 7)],
  support: { total: 0, supported: 0, reworded: 0, opinion: 0, cut: 0 },
  excluded_items: [],
  calibration_note: { bucket: "60–65", said_mid: 62, happened_pct: 58, n: 212 },
  holding: null,
};
