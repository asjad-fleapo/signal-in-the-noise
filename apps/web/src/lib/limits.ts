/**
 * Client-side preview of the paper portfolio's hard limits (logic/portfolio-and-risk.md, spec 04 Logic 9).
 * It only decides what the card shows before the click: the server checks the same limits again and refuses
 * with a 422 when they would break, so this never has the last word.
 */
import type { Portfolio } from "@/types";

/** One stock may be at most this share of practice money. */
export const POSITION_LIMIT_PCT = 10;
/** One sector may be at most this share. */
export const SECTOR_LIMIT_PCT = 30;
/** At least this share always stays in cash. */
export const CASH_FLOOR_PCT = 10;

/** Float slack when comparing weights that were rounded to one decimal. */
const EPS = 1e-9;

export interface TradePreview {
  /** Weight of this stock after the trade. */
  positionAfter: number;
  /** Weight of its sector after the trade. */
  sectorAfter: number;
  /** True when the sector total moves ("becomes"), false when it stays ("stays"). */
  sectorChanges: boolean;
  positionOk: boolean;
  sectorOk: boolean;
  /** The −8% drawdown stop is on, so nothing may be added. */
  paused: boolean;
  /** The trade passes every limit. */
  fits: boolean;
  /** The largest target weight that still passes every limit (never below what is held). */
  maxAllowedPct: number;
}

const round1 = (n: number) => Math.round(n * 10) / 10;

/**
 * Weight of `ticker` the book is aiming for: the target of its latest trade (filled or still queued), else its
 * current weight, else 0. Prices drift a filled 3.8% to 3.76%, which still counts as holding 3.8%.
 */
export function heldWeight(portfolio: Portfolio, ticker: string): number {
  const latest = portfolio.trades
    .filter((t) => t.ticker === ticker)
    .reduce<Portfolio["trades"][number] | null>((a, t) => (a === null || t.at > a.at ? t : a), null);
  if (latest) return latest.to_pct;
  return portfolio.holdings.find((h) => h.ticker === ticker)?.weight_pct ?? 0;
}

/** What moving `ticker` (in `sector`) to `weightPct` of practice money would do to the limits. */
export function previewTrade(portfolio: Portfolio, ticker: string, sector: string, weightPct: number): TradePreview {
  const held = heldWeight(portfolio, ticker);
  const sectorNow = portfolio.sectors.find((s) => s.name === sector)?.weight_pct ?? 0;
  const sectorAfter = round1(sectorNow - held + weightPct);
  const paused = portfolio.limits.some((l) => l.key === "drawdown" && l.state === "breach");
  const bound = Math.min(
    POSITION_LIMIT_PCT,
    SECTOR_LIMIT_PCT - (sectorNow - held),
    held + portfolio.cash_pct - CASH_FLOOR_PCT,
  );
  const maxAllowedPct = paused ? held : round1(Math.max(held, bound));
  const positionOk = weightPct <= POSITION_LIMIT_PCT + EPS;
  const sectorOk = sectorAfter <= SECTOR_LIMIT_PCT + EPS;
  return {
    positionAfter: weightPct,
    sectorAfter,
    sectorChanges: Math.abs(weightPct - held) > EPS,
    positionOk,
    sectorOk,
    paused,
    fits: !paused && weightPct <= maxAllowedPct + EPS,
    maxAllowedPct,
  };
}
