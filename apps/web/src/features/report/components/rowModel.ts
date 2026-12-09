/**
 * Ledger row view-model (spec 07, Logic 2–3 and 11): what each table cell shows, derived once per row
 * from the API's append-only version list. The client never edits a forecast; it only reads versions.
 */
import { istShort } from "@/lib/format";
import type { Lang, LedgerRow } from "@/types";

export type Version = LedgerRow["versions"][number];

export interface RowView {
  id: string;
  ticker: string;
  name: string;
  question: string;
  status: LedgerRow["status"];
  /** The live version (superseded = false), or the newest one if the API marks none. */
  current: Version;
  /** The version before `current`, shown struck through; null for an unrevised row. */
  prev: Version | null;
  /** Every version before `current` ("v1, v2" when there are three). */
  earlier: Version[];
  /** `current.p_yes − prev.p_yes`; 0 when unrevised. */
  delta: number;
  /** Receipts added by the latest version (0 when unknown or unrevised). */
  newSources: number;
  sourceCount: number;
  /** HH:mm IST of the current version. */
  committedTime: string;
  /** "v1 at 15:30" when revised (first version's time), else the date "9 Dec". */
  committedSub: { kind: "v1At"; time: string } | { kind: "date"; date: string };
  /** The first committed chance (the bucket the chart's callout points at). */
  firstChance: number;
}

const CLOCK = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "Asia/Kolkata",
});

/** "15:42" in IST whatever the browser's zone (spec 07, Logic 11). */
export function istClock(iso: string): string {
  return CLOCK.format(new Date(iso));
}

/** "9 Dec" / "9 दिसं" in IST. */
export function istDay(iso: string, lang: Lang): string {
  return istShort(iso, lang).split(",")[0];
}

/** Build the view-model for one ledger row. Versions arrive oldest first; an empty list is a contract error. */
export function toRowView(row: LedgerRow, lang: Lang): RowView {
  const versions = row.versions;
  const current = versions.find((v) => !v.superseded) ?? versions[versions.length - 1];
  const earlier = versions.filter((v) => v.version < current.version);
  const prev = earlier.length > 0 ? earlier[earlier.length - 1] : null;
  const first = versions[0];
  return {
    id: row.id,
    ticker: row.ticker,
    name: row.name || row.ticker,
    question: row.question,
    status: row.status,
    current,
    prev,
    earlier,
    delta: prev ? current.p_yes - prev.p_yes : 0,
    newSources: prev ? Math.max(0, current.source_count - prev.source_count) : 0,
    sourceCount: row.source_count,
    committedTime: istClock(current.committed_at),
    committedSub: prev
      ? { kind: "v1At", time: istClock(first.committed_at) }
      : { kind: "date", date: istDay(current.committed_at, lang) },
    firstChance: first.p_yes,
  };
}

/** Pages for `total` rows at `size` per page (at least 1). */
export function pageCount(total: number, size: number): number {
  return Math.max(1, Math.ceil(total / size));
}

/** Read `?page=` safely: a whole number from 1 to `pages`, else 1. */
export function parsePage(raw: string | null, pages = Number.POSITIVE_INFINITY): number {
  const n = Number(raw);
  if (!Number.isInteger(n) || n < 1) return 1;
  return Math.min(n, pages);
}
