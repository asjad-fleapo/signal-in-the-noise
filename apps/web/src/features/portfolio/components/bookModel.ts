/**
 * Pure helpers for the practice portfolio screen (spec 15). The page computes nothing about risk itself: limit
 * states, Sharpe and drawdown all come from the API. These only sort, sum and size what the API sent.
 */
import type { Holding, Limit, PendingTrade, Portfolio } from "@/types";

/** Spec 15 Logic 5: the table shows the top nine holdings, the rest collapse into one row. */
export const MAX_ROWS = 9;
/** Sharpe is never shown before this many daily returns (README rule 1). */
export const SHARPE_DAYS = 20;
/** Holdings + cash must add up to 100 within this many points (acceptance). */
export const SUM_TOLERANCE = 0.1;
/** The meter track runs to 120% of the limit, so the limit mark sits at 83.3% (spec 15 Logic 2). */
const TRACK_OVER = 1.2;
const PERCENT = 100;
/** The drawdown stop when the API sends no drawdown limit. */
export const DEFAULT_STOP = -8;

export interface CollapsedRow {
  count: number;
  weight: number;
  minChance: number;
  maxChance: number;
  /** Weighted by share of portfolio; null when no listed stock has a day change. */
  dayChange: number | null;
}

/** Holdings sorted by share of the book, largest first (ties by name so the order is stable). */
export function sortHoldings(holdings: readonly Holding[]): Holding[] {
  return [...holdings].sort((a, b) => b.weight_pct - a.weight_pct || a.name.localeCompare(b.name));
}

/** Split sorted holdings into the visible rows and one "N smaller holdings" summary (null when nothing is cut). */
export function collapseHoldings(
  holdings: readonly Holding[],
  dayChange: Readonly<Record<string, number>>,
  maxRows = MAX_ROWS,
): { rows: Holding[]; rest: CollapsedRow | null } {
  const sorted = sortHoldings(holdings);
  if (sorted.length <= maxRows) return { rows: sorted, rest: null };
  const cut = sorted.slice(maxRows);
  const chances = cut.map((h) => h.p_yes);
  const weight = sum(cut.map((h) => h.weight_pct));
  const known = cut.filter((h) => h.ticker in dayChange);
  const knownWeight = sum(known.map((h) => h.weight_pct));
  return {
    rows: sorted.slice(0, maxRows),
    rest: {
      count: cut.length,
      weight,
      minChance: Math.min(...chances),
      maxChance: Math.max(...chances),
      dayChange:
        knownWeight > 0 ? sum(known.map((h) => (dayChange[h.ticker] ?? 0) * h.weight_pct)) / knownWeight : null,
    },
  };
}

/** Share of the book in stocks plus cash. */
export function bookTotal(holdings: readonly Holding[], cashPct: number): number {
  return sum(holdings.map((h) => h.weight_pct)) + cashPct;
}

/** True when holdings plus cash make 100% within the tolerance. */
export function addsUp(holdings: readonly Holding[], cashPct: number): boolean {
  return Math.abs(bookTotal(holdings, cashPct) - PERCENT) <= SUM_TOLERANCE;
}

/** Meter fill as a % of the track: |current| over 120% of |limit|, capped at the track end. */
export function meterFill(current: number, limit: number): number {
  if (limit === 0) return 0;
  return Math.min(Math.abs(current) / (Math.abs(limit) * TRACK_OVER), 1) * PERCENT;
}

/** The limit mark's position on the track, in % (always 83.3). */
export const LIMIT_MARK = PERCENT / TRACK_OVER;

/** The short muted detail after a meter's number: the largest stock, the largest sector, or nothing for drawdown. */
export function limitSubject(portfolio: Portfolio, key: Limit["key"]): string | null {
  if (key === "position") return largest(portfolio.holdings, (h) => h.weight_pct)?.name ?? null;
  if (key === "sector") return largest(portfolio.sectors, (s) => s.weight_pct)?.name ?? null;
  return null;
}

/** Days of returns collected towards the 20 needed for a Sharpe figure. */
export function sharpeDaysDone(readyInDays: number): number {
  return Math.min(SHARPE_DAYS, Math.max(0, SHARPE_DAYS - readyInDays));
}

/** Our change against NIFTY's since the start, in points; positive means ahead. */
export function vsNifty(changePct: number, niftyChangePct: number): number {
  return round(changePct - niftyChangePct, 2);
}

/** Trend of a signed number, for a triangle plus a sign (never colour alone). */
export function direction(n: number): "up" | "down" | "flat" {
  if (n > 0) return "up";
  if (n < 0) return "down";
  return "flat";
}

/** True when any position or sector limit is over (the "trims at the next rebalance" line). */
export function anyBreach(limits: readonly Limit[]): boolean {
  return limits.some((l) => l.key !== "drawdown" && l.state === "breach");
}

/** The drawdown stop is on when the API marks the drawdown limit as breached. */
export function stopActive(limits: readonly Limit[]): boolean {
  return limits.some((l) => l.key === "drawdown" && l.state === "breach");
}

/** The stop from the drawdown limit (−8 unless the API says otherwise). */
export function stopPct(limits: readonly Limit[]): number {
  return limits.find((l) => l.key === "drawdown")?.limit ?? DEFAULT_STOP;
}
/** Months covered by a backtest, both ends included: Jan 2024 – Oct 2026 is 34. */
export function monthsBetween(from: string, to: string): number {
  const [fy, fm] = from.split("-").map(Number);
  const [ty, tm] = to.split("-").map(Number);
  if (!fy || !fm || !ty || !tm) return 0;
  return Math.max(0, (ty - fy) * 12 + (tm - fm) + 1);
}

export function sum(values: readonly number[]): number {
  return values.reduce((a, b) => a + b, 0);
}

export function round(n: number, dp: number): number {
  const f = 10 ** dp;
  return Math.round(n * f) / f;
}

function largest<T>(items: readonly T[], weight: (item: T) => number): T | undefined {
  return items.reduce<T | undefined>((best, item) => (best && weight(best) >= weight(item) ? best : item), undefined);
}

/** The earliest close any queued trade fills at (ISO date), or null when nothing is waiting. */
export function nextFillDate(queued: readonly PendingTrade[]): string | null {
  return queued.reduce<string | null>((min, q) => (min === null || q.fill_date < min ? q.fill_date : min), null);
}
