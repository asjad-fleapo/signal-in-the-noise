/**
 * Pure helpers for the What if…? screen (spec 16). The stress maths and `breaches_stop` come from the API; these
 * only pick a card, sum the hardest-hit rows and the plan, size the bars and build the custom request.
 */
import type { Holding, Portfolio, StressResult } from "@/types";
import { DEFAULT_STOP, round, sum } from "./bookModel";

/** The preset keys in screen order; the plain label of each comes from i18n. */
export const PRESET_KEYS = ["repo_50", "nifty_10", "it_15", "inr_5"] as const;
export type PresetKey = (typeof PRESET_KEYS)[number];
export const CUSTOM_KEY = "custom";

/** Plan rows smaller than this are not shown (spec 16 Logic 7). */
const MIN_TRIM = 0.1;
/** The fall bar runs from 0 to −10% unless the fall is bigger (spec 16 Logic 5). */
const MIN_SCALE = 10;
const RUPEE_ROUNDING = 100;
const PERCENT = 100;

export type CardState = "breach" | "inside" | "gain" | "flat";

export function isPreset(key: string): key is PresetKey {
  return (PRESET_KEYS as readonly string[]).includes(key);
}

/** Spec 16 Logic 1: the word state of a card, from the API's `breaches_stop` and the sign of the move. */
export function cardState(r: Pick<StressResult, "portfolio_pct" | "breaches_stop">): CardState {
  if (r.breaches_stop) return "breach";
  if (r.portfolio_pct < 0) return "inside";
  return round(r.portfolio_pct, 1) === 0 ? "flat" : "gain";
}

/** The card shown on load: the `?key=` one if it exists, else the first that crosses the stop, else the first. */
export function selectedKey(results: readonly StressResult[], wanted: string | null): string | null {
  if (wanted && results.some((r) => r.key === wanted)) return wanted;
  return (results.find((r) => r.breaches_stop) ?? results.at(0))?.key ?? null;
}

/** "about ₹84,100": the rupee size of the move, rounded to the nearest hundred. */
export function rupeesAbout(value: number, portfolioPct: number): number {
  return Math.round((value * Math.abs(portfolioPct)) / PERCENT / RUPEE_ROUNDING) * RUPEE_ROUNDING;
}

/** Points past the stop: |move + current drawdown| − |stop|, never negative. */
export function overshoot(portfolioPct: number, drawdownPct: number, stop = DEFAULT_STOP): number {
  return Math.max(0, round(Math.abs(portfolioPct + drawdownPct) - Math.abs(stop), 1));
}

/** The bar's scale in %: 10, or the fall rounded up when it is bigger. */
export function fallScale(...pcts: readonly number[]): number {
  return Math.max(MIN_SCALE, ...pcts.map((p) => Math.ceil(Math.abs(p))));
}

/** Fill width in % of the track for a fall; a gain draws no fill. */
export function fallWidth(pct: number, scale: number): number {
  return pct >= 0 ? 0 : Math.min(Math.abs(pct) / scale, 1) * PERCENT;
}

export interface WorstRow {
  ticker: string;
  name: string;
  weight: number;
  pct: number;
  cost: number;
}

export interface WorstTable {
  rows: WorstRow[];
  other: { count: number; weight: number; cost: number; avgPct: number | null };
  cashPct: number;
  total: number;
}

/**
 * Spec 16 Logic 6: the API's hardest-hit stocks with their cost in points (share × fall), then "Other N" as the
 * whole-book move minus those costs, then cash at 0. The rows always sum to the whole-book number.
 */
export function worstTable(result: StressResult, portfolio: Pick<Portfolio, "holdings" | "cash_pct">): WorstTable {
  const byTicker = new Map(portfolio.holdings.map((h) => [h.ticker, h]));
  const rows = result.worst.map((w) => {
    const h = byTicker.get(w.ticker);
    const weight = h?.weight_pct ?? 0;
    return { ticker: w.ticker, name: h?.name ?? w.ticker, weight, pct: w.pct, cost: (weight * w.pct) / PERCENT };
  });
  const listed = new Set(rows.map((r) => r.ticker));
  const others = portfolio.holdings.filter((h) => !listed.has(h.ticker));
  const otherWeight = sum(others.map((h) => h.weight_pct));
  const otherCost = result.portfolio_pct - sum(rows.map((r) => r.cost));
  return {
    rows,
    other: {
      count: others.length,
      weight: otherWeight,
      cost: otherCost,
      avgPct: otherWeight > 0 ? (otherCost / otherWeight) * PERCENT : null,
    },
    cashPct: portfolio.cash_pct,
    total: result.portfolio_pct,
  };
}

export interface PlanRow {
  ticker: string;
  name: string;
  from: number;
  to: number;
}

export interface PlanView {
  rows: PlanRow[];
  cashFrom: number;
  cashTo: number;
  /** Largest sector before the plan and its weight after (null without holdings). */
  sector: { name: string; from: number; to: number } | null;
}

/** Spec 16 Logic 7: trimmed rows in the API's order, cash after = cash + the trims, and the biggest sector after. */
export function planView(
  plan: NonNullable<StressResult["plan"]>,
  portfolio: Pick<Portfolio, "holdings" | "cash_pct">,
): PlanView {
  const names = new Map(portfolio.holdings.map((h) => [h.ticker, h.name]));
  const rows = plan
    .filter((p) => p.from_pct - p.to_pct >= MIN_TRIM)
    .map((p) => ({ ticker: p.ticker, name: names.get(p.ticker) ?? p.ticker, from: p.from_pct, to: p.to_pct }));
  const trimmed = sum(plan.map((p) => p.from_pct - p.to_pct));
  return {
    rows,
    cashFrom: portfolio.cash_pct,
    cashTo: portfolio.cash_pct + trimmed,
    sector: sectorAfter(portfolio.holdings, plan),
  };
}

/** Holdings' weights after the plan (untouched holdings keep theirs). */
export function weightsAfter(
  holdings: readonly Holding[],
  plan: NonNullable<StressResult["plan"]>,
): Record<string, number> {
  const to = new Map(plan.map((p) => [p.ticker, p.to_pct]));
  return Object.fromEntries(holdings.map((h) => [h.ticker, to.get(h.ticker) ?? h.weight_pct]));
}

function sectorAfter(holdings: readonly Holding[], plan: NonNullable<StressResult["plan"]>): PlanView["sector"] {
  const after = weightsAfter(holdings, plan);
  const before = new Map<string, number>();
  const later = new Map<string, number>();
  for (const h of holdings) {
    before.set(h.sector, (before.get(h.sector) ?? 0) + h.weight_pct);
    later.set(h.sector, (later.get(h.sector) ?? 0) + (after[h.ticker] ?? 0));
  }
  let top: string | null = null;
  for (const [name, w] of before) if (top === null || w > (before.get(top) ?? 0)) top = name;
  if (top === null) return null;
  return { name: top, from: before.get(top) ?? 0, to: later.get(top) ?? 0 };
}

/** The custom row's inputs (spec 16 Logic 11). The rupee slider is "stronger" positive. */
export interface CustomInputs {
  nifty: number;
  repo: number;
  rupee: number;
  sector: string;
  sectorMove: number;
}

/** Slider bounds, inside the API's own validation (nifty ±30, repo ±200, usdinr ±20, sector ±50). */
export const BOUNDS = {
  nifty: { min: -20, max: 10, step: 1 },
  repo: { min: -100, max: 100, step: 25 },
  rupee: { min: -10, max: 10, step: 1 },
  sectorMove: { min: -30, max: 30, step: 1 },
} as const;

/** Sectors the API accepts for a sector shock (`app/data/universe.py` SECTORS). */
export const SECTORS = [
  "Banking",
  "Financials",
  "IT",
  "Energy",
  "Telecom",
  "FMCG",
  "Pharma",
  "Auto",
  "Capital goods",
  "Power",
  "Metals",
  "Consumer",
  "Cement",
] as const;

export const ZERO_INPUTS: CustomInputs = { nifty: 0, repo: 0, rupee: 0, sector: "IT", sectorMove: 0 };

/** Keep a value inside its slider's range and on its step. */
export function clampInput(key: keyof typeof BOUNDS, value: number): number {
  const b = BOUNDS[key];
  if (!Number.isFinite(value)) return 0;
  const stepped = Math.round(value / b.step) * b.step;
  return Math.min(b.max, Math.max(b.min, stepped));
}

export function allZero(v: CustomInputs): boolean {
  return v.nifty === 0 && v.repo === 0 && v.rupee === 0 && v.sectorMove === 0;
}

export interface StressRequest {
  label: string;
  shocks: { nifty_pct?: number; repo_bps?: number; usdinr_pct?: number; sector?: Record<string, number> };
}

/** The POST body: only non-zero shocks; a weaker rupee is a positive `usdinr_pct`. */
export function customRequest(v: CustomInputs): StressRequest {
  const shocks: StressRequest["shocks"] = {};
  if (v.nifty !== 0) shocks.nifty_pct = clampInput("nifty", v.nifty);
  if (v.repo !== 0) shocks.repo_bps = clampInput("repo", v.repo);
  if (v.rupee !== 0) shocks.usdinr_pct = -clampInput("rupee", v.rupee);
  if (v.sectorMove !== 0 && (SECTORS as readonly string[]).includes(v.sector)) {
    shocks.sector = { [v.sector]: clampInput("sectorMove", v.sectorMove) };
  }
  return { label: customLabel(v), shocks };
}

const MINUS = "−";

function signed(n: number): string {
  if (n < 0) return `${MINUS}${String(Math.abs(n))}`;
  return n > 0 ? `+${String(n)}` : "0";
}

/** "NIFTY −5%, repo +25 bps, rupee −2%, IT −10%": the non-zero inputs, in Latin script for the API label. */
export function customLabel(v: CustomInputs): string {
  const parts: string[] = [];
  if (v.nifty !== 0) parts.push(`NIFTY ${signed(v.nifty)}%`);
  if (v.repo !== 0) parts.push(`repo ${signed(v.repo)} bps`);
  if (v.rupee !== 0) parts.push(`rupee ${signed(v.rupee)}%`);
  if (v.sectorMove !== 0) parts.push(`${v.sector} ${signed(v.sectorMove)}%`);
  return parts.join(", ");
}
