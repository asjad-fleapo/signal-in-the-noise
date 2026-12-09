/**
 * Pure helpers for the News check screen (spec 08 §4–5): reading the URL filters, ordering rows, and the
 * plain fields each row prints. Trust itself is decided on the server; nothing here grades an item.
 */
import type { StringKey } from "@/i18n";
import { apiGet } from "@/lib/api";
import { SHOCK_ID_RE } from "@/features/shock/components/constants";
import type { FeedItem, Lang, Run, Trust } from "@/types";

/** One cache key for the list, shared by every refetch. */
export const FEED_PATH = "/api/feed?limit=50";
/** Optional slow refresh while the page is open (spec 08 §4). */
export const FEED_POLL_MS = 60_000;

/** Server-side group order: what we used, what we held back, what we threw out (spec 08 §5). */
export const TRUST_ORDER: readonly Trust[] = ["verified", "unverified", "rejected", "injection"];

export type TrustFilterValue = Trust | "all";

/** `?trust=` read safely: anything unknown means "all". */
export function parseTrust(raw: string | null): TrustFilterValue {
  return TRUST_ORDER.find((t) => t === raw) ?? "all";
}

const TICKER_RE = /^[A-Z0-9&-]{1,20}$/;

/** `?ticker=` read safely: an NSE-style symbol, or null. */
export function parseTicker(raw: string | null): string | null {
  const v = raw?.trim().toUpperCase() ?? "";
  return TICKER_RE.test(v) ? v : null;
}

/** Groups in `TRUST_ORDER`, newest first inside each group. Returns a new array. */
export function sortItems(items: readonly FeedItem[]): FeedItem[] {
  const rank = (t: Trust) => TRUST_ORDER.indexOf(t);
  return [...items].sort(
    (a, b) => rank(a.trust) - rank(b.trust) || Date.parse(b.received_at) - Date.parse(a.received_at),
  );
}

/** Rows to show for the chosen filters, already sorted. */
export function visibleItems(items: readonly FeedItem[], trust: TrustFilterValue, ticker: string | null): FeedItem[] {
  return sortItems(items).filter(
    (i) => (trust === "all" || i.trust === trust) && (ticker === null || i.tickers.includes(ticker)),
  );
}

/** Counts per trust over `items` (used when a ticker filter narrows the list below the API's totals). */
export function countItems(items: readonly FeedItem[]): Record<Trust, number> {
  const out: Record<Trust, number> = { verified: 0, unverified: 0, rejected: 0, injection: 0 };
  for (const i of items) out[i.trust] += 1;
  return out;
}

/** The one plain sentence for a row: `trust_reason`, else the first failed check, else the first check. */
export function reasonSentence(item: FeedItem): string {
  if (item.trust_reason.trim() !== "") return item.trust_reason;
  return (item.reasons.find((r) => r.ok === false) ?? item.reasons.at(0))?.text ?? "";
}

/** Hostname of an http(s) link, or null for anything else (never a `javascript:` or `data:` link). */
export function domainOf(raw: string | null): string | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    return u.protocol === "https:" || u.protocol === "http:" ? u.hostname : null;
  } catch {
    return null;
  }
}

export const ORIGIN_WORDS: Record<FeedItem["origin"], StringKey> = {
  rbi: "news.originRbi",
  exchange: "news.originExchange",
  rss: "news.originRss",
  social: "news.originSocial",
  user: "news.originUser",
};

const IST_MS = 330 * 60_000;
const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जन", "फ़र", "मार्च", "अप्रै", "मई", "जून", "जुला", "अग", "सितं", "अक्टू", "नवं", "दिसं"],
};

/** When an item arrived, in IST: `{ today: "10:15" }` for today, else `{ date: "4 Dec" }`. */
export function arrivedAt(iso: string, lang: Lang, now: Date = new Date()): { today: string } | { date: string } {
  const ist = new Date(Date.parse(iso) + IST_MS);
  const nowIst = new Date(now.getTime() + IST_MS);
  if (ist.toISOString().slice(0, 10) === nowIst.toISOString().slice(0, 10)) {
    return { today: ist.toISOString().slice(11, 16) };
  }
  return { date: `${ist.getUTCDate()} ${MONTHS[lang][ist.getUTCMonth()]}` };
}

/** A safe link to the check that produced a row, or null. */
export function shockLink(item: FeedItem): string | null {
  return item.shock_id && SHOCK_ID_RE.test(item.shock_id) ? `/shock/${item.shock_id}` : null;
}

/** The shock running now, from the runs list (a 409 body's `shock_id` does not reach `ApiError`). */
export async function runningShockId(): Promise<string | null> {
  try {
    const { runs } = await apiGet<{ runs: Run[] }>("/api/runs?limit=10");
    const id = runs.find((r) => r.kind === "shock" && r.status === "running")?.shock?.id ?? null;
    return id && SHOCK_ID_RE.test(id) ? id : null;
  } catch {
    return null;
  }
}
