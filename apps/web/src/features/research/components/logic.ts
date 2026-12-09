/** Pure helpers for the Research screen: passage slicing, receipt lookups and display rules (specs 03-05). */
import { pct } from "@/lib/format";
import type { Agent, Claim, Receipt, Research, Source } from "@/types";

export type Tab = "team" | "verdict";
/** Ids tying each tab to its panel (ARIA tabs pattern). */
export const tabId = (tab: Tab) => `research-tab-${tab}`;
export const panelId = (tab: Tab) => `research-panel-${tab}`;

/** `?tab` value → tab; anything else is the team chat (spec 03 Logic 1). */
export function parseTab(raw: string | null): Tab {
  return raw === "verdict" ? "verdict" : "team";
}

/** "6%" for whole numbers, "3.8%" otherwise. */
export function weight(n: number): string {
  return pct(n, Number.isInteger(n) ? 0 : 1, false);
}

export interface PassageParts {
  before: string;
  quote: string;
  after: string;
  /** The offsets and the quote disagreed and the quote could not be found: show it alone. */
  alone: boolean;
}

/**
 * Split a passage into the text before the quote, the quote and the text after (spec 05 Logic 4).
 * Offsets are trusted only when they slice out exactly `quote`; otherwise the quote is searched for,
 * and if it is not in the text at all it is shown alone.
 */
export function slicePassage(text: string, quote: string, start: number, end: number): PassageParts {
  if (start >= 0 && end <= text.length && start < end && text.slice(start, end) === quote) {
    return { before: text.slice(0, start), quote, after: text.slice(end), alone: false };
  }
  const at = quote ? text.indexOf(quote) : -1;
  if (at < 0) return { before: "", quote, after: "", alone: true };
  return { before: text.slice(0, at), quote, after: text.slice(at + quote.length), alone: false };
}

/**
 * The support a finding is shown with. A Checked or Reworded claim without a receipt is a data error and is
 * shown as Cut, never as a fact (spec 03 Logic 5).
 */
export function shownSupport(claim: Claim): Claim["support"] {
  if ((claim.support === "supported" || claim.support === "reworded") && claim.receipts.length === 0) {
    console.warn("claim without receipt", claim.id);
    return "cut";
  }
  return claim.support;
}

/** Receipts a claim may show: none for opinion and cut, and only labels that exist in the doc. */
export function claimReceipts(claim: Claim, support: Claim["support"], receipts: Receipt[]): Receipt[] {
  if (support === "opinion" || support === "cut") return [];
  return claim.receipts.flatMap((label) => receipts.filter((r) => r.label === label));
}

const AGENT_ORDER: Record<Agent | "research", number> = { research: 0, bull: 1, bear: 2, skeptic: 3, judge: 4 };

/** Published claims citing `label`: findings first, then turns in debate order (spec 05 Logic 5-6). */
export function claimsCiting(research: Research, label: string): Claim[] {
  const seen = new Set<string>();
  return [...research.findings, ...research.claims]
    .filter((c) => {
      if (seen.has(c.id) || c.support === "cut" || !c.receipts.includes(label)) return false;
      seen.add(c.id);
      return true;
    })
    .sort((a, b) => AGENT_ORDER[a.agent] - AGENT_ORDER[b.agent]);
}

/** What was read, by source kind: distinct pages for filings, distinct sources for the rest. */
export function readCounts(receipts: Receipt[]): Partial<Record<Source["kind"], number>> {
  const keys: Partial<Record<Source["kind"], Set<string>>> = {};
  for (const r of receipts) {
    const kind = r.source.kind;
    const key = kind === "filing" ? `${r.source.id}:${String(r.passage.page)}` : r.source.id;
    (keys[kind] ??= new Set()).add(key);
  }
  return Object.fromEntries(Object.entries(keys).map(([k, v]) => [k, v.size]));
}

/** Trust badge words: "Official source" for verified filings and RBI, otherwise the trust label (spec 05 Logic 3). */
export function isOfficial(source: Source): boolean {
  return source.trust === "verified" && (source.kind === "filing" || source.kind === "rbi");
}

/** Initials for the header tile: "HDFC Bank" → "HB". */
export function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean);
  return words
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join("");
}
