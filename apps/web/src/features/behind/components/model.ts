/**
 * View models for the runs table and the data-source cells (spec 19 §5 rules 9 and 12). Pure: they only map API
 * fields to string keys, icons and links, so every outcome word is tested without rendering.
 */
import type { StringKey } from "@/i18n";
import type { Health, Run } from "@/types";

/** Rows shown in "Last runs" (rule 9). */
export const MAX_ROWS = 4;

export type Tone = "ok" | "bad" | "trick" | "wait";
export type OutcomeIcon = "i-check" | "i-x" | "i-tri" | "i-hourglass" | "i-warn";

export interface Outcome {
  tone: Tone;
  icon: OutcomeIcon;
  key: StringKey;
  vars?: Record<string, number>;
}

/** The second line of a runs-table row: never colour alone, always an icon and words. */
export function runOutcome(run: Run): Outcome {
  if (run.kind === "shock" && run.shock) {
    switch (run.shock.outcome) {
      case "changed":
        return { tone: "ok", icon: "i-check", key: "behind.outReal", vars: { n: run.shock.stocks_rethought } };
      case "rejected":
        return { tone: "bad", icon: "i-x", key: "behind.outFake" };
      case "quarantined":
        return { tone: "trick", icon: "i-tri", key: "behind.outTrick" };
      case "held":
        return { tone: "wait", icon: "i-hourglass", key: "behind.outHeld" };
    }
  }
  const vars = { done: run.stocks_done, total: run.stocks_total };
  switch (run.status) {
    case "done":
      return { tone: "ok", icon: "i-check", key: "behind.outDone", vars };
    case "partial":
      return { tone: "trick", icon: "i-warn", key: "behind.outPartial", vars };
    case "failed":
      return { tone: "bad", icon: "i-x", key: "behind.outFailed" };
    default:
      return { tone: "wait", icon: "i-hourglass", key: "behind.outRunning", vars };
  }
}

/** Where a row opens: the report card for a full run, the shock's result page for a shock. */
export function runTarget(run: Run): string | null {
  if (run.kind === "full") return "/report-card";
  return run.shock ? `/shock/${encodeURIComponent(run.shock.id)}` : null;
}

/** The newest `max` runs, oldest first, so the story reads down the page (rule 9). The API lists newest first. */
export function lastRuns(runs: readonly Run[], max = MAX_ROWS): Run[] {
  return [...runs.slice(0, max)].reverse();
}

/** A full run that is still going, if any (found after a 409 to follow it). */
export function runningFull(runs: readonly Run[]): Run | null {
  return runs.find((r) => r.kind === "full" && (r.status === "running" || r.status === "queued")) ?? null;
}

export type SourceKey = "prices" | "filings" | "rbi" | "news";
/** The four sources the desk reads, in the card's order. */
export const SOURCE_KEYS: readonly SourceKey[] = ["prices", "filings", "rbi", "news"];

type SourceStatus = NonNullable<Health["data_sources"]>[number];

export interface SourceCell {
  key: SourceKey;
  name: StringKey;
  /** ISO time data last arrived, or null (never since the API started). */
  at: string | null;
  status: { key: StringKey; cls: string; icon: "i-check" | "i-clock" | "i-warn" | "i-x" | "i-doc" | "i-info" };
  note: string | null;
}

/** Rule 12, mapped onto the statuses `/health` really returns (`ok | stale | fixture | down`). */
function statusOf(key: SourceKey, s: SourceStatus | undefined): SourceCell["status"] {
  switch (s?.status) {
    case "ok":
      // Prices come from yfinance, which is always delayed: that is normal, not a fault.
      return key === "prices"
        ? { key: "behind.srcDelayed", cls: "cs-op", icon: "i-clock" }
        : { key: "behind.srcFresh", cls: "cs-ok", icon: "i-check" };
    case "stale":
      return { key: "behind.srcOld", cls: "cs-op", icon: "i-warn" };
    case "fixture":
      return { key: "behind.srcSnapshot", cls: "cs-re", icon: "i-doc" };
    case "down":
      return { key: "behind.srcDown", cls: "cs-cut", icon: "i-x" };
    default:
      return { key: "behind.srcNone", cls: "cs-op", icon: "i-info" };
  }
}

/** One cell per known source; a source `/health` has not reported yet shows "n/a", never a made-up time. */
export function sourceCells(list: Health["data_sources"]): SourceCell[] {
  return SOURCE_KEYS.map((key) => {
    const s = list?.find((x) => x.key === key);
    return {
      key,
      name: `behind.src_${key}`,
      at: s?.last_fetched_at ?? null,
      status: statusOf(key, s),
      note: s?.note ?? null,
    };
  });
}
