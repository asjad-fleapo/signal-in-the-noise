/** Report card test data (spec 07 frame numbers, used only as fixtures) and a render helper. */
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { LangProvider } from "@/i18n";
import type { Calibration, Lang, LedgerRow, LedgerSummary } from "@/types";

type Version = LedgerRow["versions"][number];

const V1_AT = "2026-12-09T15:30:00+05:30";
const V2_AT = "2026-12-09T15:42:00+05:30";

export function version(over: Partial<Version> = {}): Version {
  return {
    version: 1,
    p_yes: 55,
    band: [48, 61],
    committed_at: V1_AT,
    reason: null,
    superseded: false,
    source_count: 5,
    ...over,
  };
}

export function row(over: Partial<LedgerRow> = {}): LedgerRow {
  return {
    id: "F-0285",
    ticker: "INFY",
    name: "Infosys",
    question: "Beats NIFTY 50 by 6 Jan 2027?",
    status: "open",
    source_count: 5,
    resolves_on: "2027-01-06",
    versions: [version()],
    ...over,
  };
}

/** HDFC Bank: 62 → 54 (▼8), range 55–68 → 47–60, +1 receipt, reason "RBI shock 15:42". */
export const HDFC = row({
  id: "F-0281",
  ticker: "HDFCBANK",
  name: "HDFC Bank",
  source_count: 7,
  versions: [
    version({ p_yes: 62, band: [55, 68], superseded: true, source_count: 6 }),
    version({ version: 2, p_yes: 54, band: [47, 60], committed_at: V2_AT, reason: "RBI shock 15:42", source_count: 7 }),
  ],
});

/** TCS: 47 → 49 (▲2). */
export const TCS = row({
  id: "F-0284",
  ticker: "TCS",
  name: "Tata Consultancy Services",
  versions: [
    version({ p_yes: 47, band: [40, 54], superseded: true }),
    version({ version: 2, p_yes: 49, band: [42, 56], committed_at: V2_AT, reason: "RBI shock 15:42" }),
  ],
});

export const INFY = row();

export const SUMMARY: LedgerSummary = {
  run_id: 7,
  open: 40,
  resolved: 0,
  avg_p_yes: 52.4,
  next_resolution: "2027-01-06",
  brier_live: null,
  revised: 4,
};

export const CALIBRATION: Calibration = {
  label: "Backtest",
  from: "2024-01-02",
  to: "2026-10-06",
  n: 1480,
  brier: 0.2592,
  brier_baseline: 0.25,
  skill_pct: -4,
  buckets: [
    { lo: 40, hi: 45, said_mid: 42.5, happened_pct: 44, n: 168 },
    { lo: 45, hi: 50, said_mid: 47.5, happened_pct: 46, n: 301 },
    { lo: 50, hi: 55, said_mid: 52.5, happened_pct: 51, n: 356 },
    { lo: 55, hi: 60, said_mid: 57.5, happened_pct: 55, n: 287 },
    { lo: 60, hi: 65, said_mid: 62.5, happened_pct: 58, n: 212 },
    { lo: 65, hi: 70, said_mid: 67.5, happened_pct: 61, n: 104 },
    { lo: 70, hi: null, said_mid: 72.5, happened_pct: 63, n: 12 },
  ],
  readout: {
    en: "4% worse than a coin flip (lower is better). High chances came true less often than said.",
    hi: "सिक्का उछालने से 4% ख़राब (कम स्कोर अच्छा)। ऊँची संभावनाएँ कहे से कम बार सच हुईं।",
  },
  caveat: {
    en: "Backtests can flatter. Live forecasts resolve from 6 Jan 2027.",
    hi: "बैकटेस्ट असल से बेहतर दिख सकते हैं। लाइव अनुमानों के नतीजे 6 जन 2027 से आएँगे।",
  },
  live_resolves_from: "2027-01-06",
};

export const README = [
  "## Forecast outputs (run #7, 9 Dec 2026 15:30 IST, horizon 4w)",
  "",
  "| Stock | P(beat NIFTY 50) | Version |",
  "| HDFCBANK | 54% | v2 (RBI shock) |",
  "| ICICIBANK | 53% | v2 (RBI shock) |",
  "| … 38 more rows | | |",
  "## Paper portfolio (BACKTEST)",
].join("\n");

/** Render inside the language provider and a router (rows link to research). */
export function renderWith(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <MemoryRouter>{ui}</MemoryRouter>
    </LangProvider>,
  );
}
