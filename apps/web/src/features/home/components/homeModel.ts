/**
 * Pure data shaping for Home (spec 02 §5): ranking, the collapsed slice, the average, the fear meter,
 * the fakes card lines and the limit details. No React, no fetch: every function here is unit-tested.
 */
import type { FeedItem, Forecast, Lang, MarketStrip, Portfolio, Run } from "@/types";

/** Rows shown above and below the "+N more in the middle" row (spec 02 §5.3). */
export const TOP_ROWS = 5;
export const BOTTOM_ROWS = 3;

/** Fear meter scale and words (spec 02 §5.8). */
export const VIX_FLOOR = 10;
export const VIX_CEIL = 30;
export const VIX_LOW_BELOW = 15;
export const VIX_HIGH_ABOVE = 22;
/** The knob never touches the bar's ends, so it stays visible. */
export const KNOB_MIN_PCT = 8;
export const KNOB_MAX_PCT = 92;

const IST_OFFSET_MS = 330 * 60_000;
const PERCENT = 100;

export interface RankedRow {
  rank: number;
  forecast: Forecast;
  /** False when the run is partial and this stock has no forecast from it (spec 20 Logic 6). */
  ready: boolean;
}

export interface CollapsedView {
  top: RankedRow[];
  /** The hidden middle, or null when every row fits (fewer than TOP + BOTTOM + 1 rows). */
  middle: { count: number; from: number; to: number } | null;
  bottom: RankedRow[];
}

/** True when `forecast` belongs to an older run than a partial `run`: it gets no chance on Home. */
export function isNotReady(forecast: Forecast, run: Run | null): boolean {
  return run?.status === "partial" && forecast.run_id < run.id;
}

/**
 * Rank the server's list (already sorted by `p_yes`, ties A to Z). Rows that are not ready move to the end in
 * their server order; rank is the position after that, starting at 1.
 */
export function rankRows(forecasts: readonly Forecast[], run: Run | null): RankedRow[] {
  const ready = forecasts.filter((f) => !isNotReady(f, run));
  const waiting = forecasts.filter((f) => isNotReady(f, run));
  return [...ready, ...waiting].map((forecast, i) => ({ rank: i + 1, forecast, ready: i < ready.length }));
}

/** Rows 1–5, the middle count and the last 3; all rows and no middle when there are fewer than 9. */
export function collapse(rows: readonly RankedRow[]): CollapsedView {
  if (rows.length <= TOP_ROWS + BOTTOM_ROWS) return { top: [...rows], middle: null, bottom: [] };
  const count = rows.length - TOP_ROWS - BOTTOM_ROWS;
  return {
    top: rows.slice(0, TOP_ROWS),
    middle: { count, from: TOP_ROWS + 1, to: TOP_ROWS + count },
    bottom: rows.slice(-BOTTOM_ROWS),
  };
}

/** Mean `p_yes` of the ready rows to one decimal ("52.4"), or null when none is ready. */
export function averageChance(rows: readonly RankedRow[]): string | null {
  const ready = rows.filter((r) => r.ready);
  if (ready.length === 0) return null;
  const sum = ready.reduce((acc, r) => acc + r.forecast.p_yes, 0);
  return (sum / ready.length).toFixed(1);
}

/** Tickers of the rows that are not ready, in rank order. */
export function notReadyTickers(rows: readonly RankedRow[]): string[] {
  return rows.filter((r) => !r.ready).map((r) => r.forecast.ticker);
}

export type Direction = "up" | "down" | "flat";

/** ▲ above zero, ▼ below, flat at exactly zero (spec 02 §5.6). */
export function direction(changePct: number): Direction {
  if (changePct > 0) return "up";
  if (changePct < 0) return "down";
  return "flat";
}

/** India VIX from the market strip, or null when the strip has none. */
export function vixOf(market: MarketStrip): number | null {
  return market.indices.find((i) => i.key === "INDIAVIX")?.value ?? null;
}

/** Knob position on the fear bar, in % (spec 02 §5.8), kept between 8% and 92%. */
export function fearKnobPct(vix: number): number {
  const raw = Math.min(1, Math.max(0, (vix - VIX_FLOOR) / (VIX_CEIL - VIX_FLOOR))) * PERCENT;
  return Math.min(KNOB_MAX_PCT, Math.max(KNOB_MIN_PCT, raw));
}

export type FearLevel = "low" | "medium" | "high";

/** "Low" under 15, "High" above 22, "Medium" between (spec 02 §5.8). */
export function fearLevel(vix: number): FearLevel {
  if (vix < VIX_LOW_BELOW) return "low";
  if (vix > VIX_HIGH_ABOVE) return "high";
  return "medium";
}

/** The bold line of a fake: the file name for a trick PDF, else the headline in quotes. */
export function fakeHeading(item: FeedItem): string {
  return item.file_name ?? `“${item.title}”`;
}

/** The one-line reason: the server's `trust_reason`, else the first two failed checks joined. */
export function fakeReason(item: FeedItem): string {
  if (item.trust_reason.trim()) return item.trust_reason;
  return item.reasons
    .filter((r) => r.ok === false)
    .slice(0, 2)
    .map((r) => r.text)
    .join(" ");
}

/**
 * "TCS stays 47": the forecast of the item's first ticker, only when no revision of it was committed
 * after the item arrived, so the number shown is one the fake did not change (spec 02 §5.9).
 */
export function staysFor(item: FeedItem, forecasts: readonly Forecast[]): { ticker: string; p: number } | null {
  const ticker = item.tickers[0];
  const f = forecasts.find((x) => x.ticker === ticker);
  if (!f) return null;
  const revisedAfter = f.version > 1 && new Date(f.committed_at).getTime() > new Date(item.received_at).getTime();
  return revisedAfter ? null : { ticker: f.ticker, p: f.p_yes };
}

/** True when `iso` falls on the same IST calendar day as `now`. */
export function isTodayIst(iso: string, now: Date = new Date()): boolean {
  return istDate(iso).toISOString().slice(0, 10) === istDate(now.toISOString()).toISOString().slice(0, 10);
}

/** The caught items to list: received today (IST), newest first as the server sends them. */
export function caughtToday(items: readonly FeedItem[], now: Date = new Date()): FeedItem[] {
  return items.filter((i) => (i.trust === "rejected" || i.trust === "injection") && isTodayIst(i.received_at, now));
}

/** The short detail after a limit's label: the biggest holding's name, the biggest sector, or nothing. */
export function limitDetail(portfolio: Portfolio, key: "position" | "sector" | "drawdown"): string | undefined {
  if (key === "position") return largest(portfolio.holdings, (h) => h.weight_pct)?.name;
  if (key === "sector") return largest(portfolio.sectors, (s) => s.weight_pct)?.name;
  return undefined;
}

function largest<T>(items: readonly T[], weight: (item: T) => number): T | undefined {
  return items.reduce<T | undefined>((best, item) => (best && weight(best) >= weight(item) ? best : item), undefined);
}

/** A Date whose UTC fields read as the IST wall clock of `iso`. */
function istDate(iso: string): Date {
  return new Date(new Date(iso).getTime() + IST_OFFSET_MS);
}

/** "15:30 IST" */
export function istClock(iso: string): string {
  const d = istDate(iso);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} IST`;
}

const WEEKDAYS: Record<Lang, readonly string[]> = {
  en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
  hi: ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"],
};

/** "Wed" / "बुध", the IST weekday of `iso`. */
export function istWeekday(iso: string, lang: Lang): string {
  return WEEKDAYS[lang][istDate(iso).getUTCDay()];
}
