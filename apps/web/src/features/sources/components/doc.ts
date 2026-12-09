/**
 * Pure helpers for the source viewer (spec 06): quote offsets, the list of highlights, the page-tick strip,
 * the short fingerprint and the IST fetch time. Kept apart from the components so the maths is tested alone.
 */
import type { Lang, SourceView } from "@/types";

export type ViewPage = SourceView["pages"][number];
export type ViewBlock = ViewPage["blocks"][number];
export type UsedInRow = SourceView["used_in"][number];

/** A source id the API accepts (`app/services/sources.py`); anything else is not fetched. */
export const SOURCE_ID = /^src_[a-z0-9_]{1,160}$/;

/** Above this many pages the tick strip keeps only cited pages plus the first and last (spec 06 §6). */
export const MAX_TICKS = 40;

/** Trust values whose document body is never shown (spec 06 §6, "Quarantined or rejected"). */
export const HIDDEN_TRUST = new Set(["injection", "rejected"]);

/** A block's text cut around its quote. `quote` is null when the offsets are missing or out of range. */
export interface QuoteParts {
  before: string;
  quote: string | null;
  after: string;
}

/**
 * Split `text` at `[start, end)`. Offsets count Unicode code points, as Python's `str` does on the API side,
 * so an emoji or other astral character before the quote does not shift the highlight.
 */
export function splitQuote(text: string, start?: number, end?: number): QuoteParts {
  const chars = Array.from(text);
  if (
    start === undefined ||
    end === undefined ||
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 0 ||
    end <= start ||
    end > chars.length
  ) {
    return { before: text, quote: null, after: "" };
  }
  return {
    before: chars.slice(0, start).join(""),
    quote: chars.slice(start, end).join(""),
    after: chars.slice(end).join(""),
  };
}

/** One cited block, in page order: what "Highlight i of n" steps through. */
export interface Highlight {
  /** Stable key: `<page>:<block index>`. */
  key: string;
  page: number;
  block: number;
  labels: string[];
  /** The label printed in the margin tag (spec 06 Logic 9). */
  label: string;
}

/** The margin label for a block: the first one the query's ticker uses, else the first one. */
export function tagLabel(labels: string[], usedIn: UsedInRow[], ticker: string | null): string {
  if (ticker !== null) {
    const own = labels.find((l) => usedIn.some((u) => u.ticker === ticker && u.label === l));
    if (own !== undefined) return own;
  }
  return labels[0] ?? "";
}

/** Every cited block in page order (spec 06 Logic 6). */
export function highlights(pages: ViewPage[], usedIn: UsedInRow[], ticker: string | null): Highlight[] {
  const out: Highlight[] = [];
  for (const p of [...pages].sort((a, b) => a.page - b.page)) {
    p.blocks.forEach((b, i) => {
      if (!b.cited) return;
      const labels = b.labels ?? [];
      out.push({
        key: `${String(p.page)}:${String(i)}`,
        page: p.page,
        block: i,
        labels,
        label: tagLabel(labels, usedIn, ticker),
      });
    });
  }
  return out;
}

/** Index of the highlight for `receipt`, or 0 (the first cited block) when it is missing or unknown. */
export function focusIndex(list: Highlight[], receipt: string | null): number {
  if (receipt === null) return 0;
  const i = list.findIndex((h) => h.labels.includes(receipt));
  return i === -1 ? 0 : i;
}

/** The used-in rows for one highlight, the query's ticker first (spec 06 Logic 7). */
export function rowsFor(usedIn: UsedInRow[], h: Highlight | undefined, ticker: string | null): UsedInRow[] {
  if (!h) return [];
  const rows = usedIn.filter((u) => h.labels.includes(u.label));
  if (ticker === null) return rows;
  return [...rows.filter((u) => u.ticker === ticker), ...rows.filter((u) => u.ticker !== ticker)];
}

/** A tick in the page strip: a page number, or a gap ("…") when the strip is shortened. */
export type Tick = number | "gap";

/** Page ticks 1..pages; above `MAX_TICKS` only cited pages plus first and last, with gaps between. */
export function ticks(pages: number | null, cited: number[]): Tick[] {
  if (pages === null || pages < 1) return [];
  const all = Array.from({ length: pages }, (_, i) => i + 1);
  if (pages <= MAX_TICKS) return all;
  const keep = [...new Set([1, ...cited.filter((p) => p >= 1 && p <= pages), pages])].sort((a, b) => a - b);
  const out: Tick[] = [];
  keep.forEach((p, i) => {
    if (i > 0 && p - (keep[i - 1] ?? p) > 1) out.push("gap");
    out.push(p);
  });
  return out;
}

/** Distinct pages that hold a highlight, ascending. */
export function citedPages(list: Highlight[]): number[] {
  return [...new Set(list.map((h) => h.page))].sort((a, b) => a - b);
}

/** "9f2c41e7…b3a0d85c": first and last 8 hex characters of the sha256. */
export function shortSha(sha: string): string {
  return sha.length <= 16 ? sha : `${sha.slice(0, 8)}…${sha.slice(-8)}`;
}

/** "4", "4 and 7", "4, 7 and 9" with the language's "and". */
export function joinList(items: (string | number)[], and: string): string {
  const s = items.map(String);
  if (s.length <= 1) return s.join("");
  return `${s.slice(0, -1).join(", ")} ${and} ${s[s.length - 1] ?? ""}`;
}

const IST = "Asia/Kolkata";

/** "9 Dec 2026, 15:24 IST" (en) / "9 दिसं 2026, 15:24 IST" (hi), whatever the browser's zone. */
export function istDateTime(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const locale = lang === "hi" ? "hi-IN" : "en-IN";
  const date = new Intl.DateTimeFormat(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: IST,
  }).format(d);
  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: IST,
  }).format(d);
  return `${date}, ${time} IST`;
}

/** The original's URL only when it is plain http(s); a stored `javascript:` or `data:` link is never rendered. */
export function safeUrl(url: string | null): string | null {
  if (url === null) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

/** A ticker from the query string, when it looks like one (upper-case NSE symbol). */
export function cleanTicker(raw: string | null): string | null {
  return raw !== null && /^[A-Z0-9&-]{1,20}$/.test(raw) ? raw : null;
}

/** The research Team tab scrolled to one claim (spec 06 §2). */
export function claimHref(ticker: string, claimId: string): string {
  return `/research/${encodeURIComponent(ticker)}?tab=team#${encodeURIComponent(claimId)}`;
}
