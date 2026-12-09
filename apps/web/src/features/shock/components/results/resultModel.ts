/**
 * Pure views over a finished `ShockResult` (specs 12–14 §5): the seven checklist rows rebuilt without the
 * stream, the hero stock, the meter scales, the safe form of a hidden line and the screen-reader summary.
 * Nothing here reads the clock or the network, so a reload gives exactly what the live stream gave.
 */
import type { useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { Lang, ShockDiff, ShockResult, ShockStep } from "@/types";
import { SHOCK_STEPS } from "../constants";
import { type StepView, deriveSteps } from "../deriveSteps";
import { type CheckView, type StepState, initialShockState } from "../shockReducer";

export type Translate = ReturnType<typeof useLang>["t"];

/** Stocks the team follows: "36 other stocks: no change" is this minus the diffs (spec 12 Logic). */
export const UNIVERSE = 40;
/** Hard position limit of the practice book, in % (logic/portfolio-and-risk.md). */
export const POSITION_LIMIT_PCT = 10;
/** The sector track shows 0–120% of its limit, so the limit mark sits at 83.3% (spec 12 Logic). */
export const SECTOR_SCALE = 1.2;
/** At most this many rows in "Others moved a little"; the rest is a count. */
export const OTHERS_MAX = 3;
/** A hidden line is cut to this many characters before display (spec 14 Logic). */
export const HIDDEN_MAX = 200;
/** How long after a run's end the result still counts as "just arrived" (reveal + focus). */
export const ARRIVAL_GRACE_MS = 20_000;
/** The big number counts from before to after over this long, once, on live arrival. */
export const COUNT_MS = 600;

/**
 * Labels the shock API adds on top of the contract (`ShockView` in apps/api/app/shock/models.py): set for a
 * preset checked against saved copies, and for a recorded replay. The screen shows its own EN/HI words.
 */
export interface ResultLabels {
  sample_note?: string | null;
  replay_note?: string | null;
}

/** 1-based step number of `stopped_at`, or null when the run went the whole way. */
export function stoppedStep(result: ShockResult): number | null {
  return result.stopped_at ? SHOCK_STEPS.indexOf(result.stopped_at) + 1 : null;
}

/** The step where a failed run broke: `stopped_at`, else the last one. */
function brokenStep(result: ShockResult): ShockStep {
  return result.stopped_at ?? SHOCK_STEPS[SHOCK_STEPS.length - 1];
}

function stopState(result: ShockResult): StepState {
  if (result.status === "failed" || result.outcome === "rejected") return "fail";
  return "warn";
}

/** `item.reasons` as checklist lines. A file judged unsafe (not false) uses the amber style (spec 14 Logic). */
export function reasonChecks(result: ShockResult): CheckView[] {
  const unsafe = result.item.trust === "injection";
  return result.item.reasons.map((r, i) => ({
    key: `reason_${String(i)}`,
    state: r.ok === true ? "ok" : r.ok === false && !unsafe ? "fail" : "warn",
    text: r.text,
    note: null,
  }));
}

function receivedDetail(result: ShockResult, t: Translate, lang: Lang): string {
  const { item } = result;
  const kind = item.file_name
    ? t("shockResult.kindFile")
    : item.url
      ? t("shockResult.kindLink")
      : t("shockResult.kindText");
  return `${istShort(item.received_at, lang)} · ${kind}`;
}

function riskDetail(result: ShockResult, t: Translate): string {
  const p = result.portfolio;
  if (!p) return t("shockResult.detailRiskNone");
  const over = p.sector.some((s) => s.to_pct > s.limit_pct) || p.changes.some((c) => c.to_pct > POSITION_LIMIT_PCT);
  return over ? t("shockResult.detailRiskOver") : t("shockResult.detailRiskOk");
}

function doneDetail(key: ShockStep, result: ShockResult, t: Translate, lang: Lang): string | null {
  const n = result.diffs.length;
  switch (key) {
    case "received":
      return receivedDetail(result, t, lang);
    case "scan":
      return t("shockResult.detailScanClean");
    case "research":
      return result.new_receipts.length > 0 ? null : t("shockResult.detailNoReceipts");
    case "debate":
      return n > 0 ? t("shockResult.detailDebate", { n }) : t("shockResult.detailNone");
    case "judge":
      return n > 0 ? t("shockResult.detailJudge", { n }) : t("shockResult.detailNone");
    case "risk":
      return riskDetail(result, t);
    default:
      return null;
  }
}

/**
 * The checklist of frames 12–14 from the result alone (spec 12 Logic "Building the checklist"): steps before
 * the stop are done, the stop is `fail` (fake, or a broken run) or `warn` (trick, unconfirmed), later steps
 * are skipped. The reasons sit under the step that judged them. Reuses `deriveSteps` so rows look the same.
 */
export function resultSteps(result: ShockResult, t: Translate, lang: Lang): StepView[] {
  const live = initialShockState();
  const failed = result.status === "failed";
  const stop = failed ? brokenStep(result) : result.stopped_at;
  const stopAt = stop ? SHOCK_STEPS.indexOf(stop) : SHOCK_STEPS.length;
  const reasonsUnder: ShockStep = result.stopped_at === "scan" ? "scan" : "verify";
  SHOCK_STEPS.forEach((key, i) => {
    const step = live.steps[key];
    if (i < stopAt) {
      step.state = "done";
      step.detail = doneDetail(key, result, t, lang);
    } else if (i === stopAt) {
      step.state = stopState(result);
      step.detail = failed ? t("shockResult.detailFailed") : t("shockResult.stoppedHere");
    } else {
      step.state = failed ? "pending" : "skip";
    }
    if (key === reasonsUnder && i <= stopAt) step.checks = reasonChecks(result);
    // StepList prints a stop's detail above its checks only for `fail`; an amber stop says it on its last check.
    if (i === stopAt && step.state === "warn" && step.checks.length > 0) {
      const last = step.checks.length - 1;
      step.checks[last] = { ...step.checks[last], note: t("shockResult.stoppedHere") };
    }
  });
  if (stopAt > SHOCK_STEPS.indexOf("research")) live.receipts = result.new_receipts;
  return deriveSteps(live);
}

/** "38 s", or "under 1 s" for the scanner's sub-second stop. */
export function runTime(seconds: number, t: Translate): string {
  return seconds < 1 ? t("shockResult.underSecond") : t("shockResult.seconds", { s: Math.round(seconds) });
}

/**
 * The hero stock: largest move first; on a tie the one held in the practice book, then A–Z (spec 12 Logic).
 * Rows where nothing moved are dropped.
 */
export function rankDiffs(diffs: readonly ShockDiff[], held: readonly string[]): ShockDiff[] {
  const moved = (d: ShockDiff) => Math.abs(d.after - d.before);
  return diffs
    .filter((d) => d.after !== d.before)
    .sort(
      (a, b) =>
        moved(b) - moved(a) ||
        Number(held.includes(b.ticker)) - Number(held.includes(a.ticker)) ||
        a.ticker.localeCompare(b.ticker),
    );
}

/** Width in % of a position meter: 0 to the position limit. */
export function positionFill(pct: number, limit = POSITION_LIMIT_PCT): number {
  return clampPct((pct / limit) * 100);
}

/** Width in % of a sector meter: 0 to 120% of its limit. */
export function sectorFill(pct: number, limit: number): number {
  return clampPct((pct / (limit * SECTOR_SCALE)) * 100);
}

function clampPct(n: number): number {
  return Number.isFinite(n) ? Math.min(100, Math.max(0, n)) : 0;
}

/**
 * Control characters (C0, DEL, C1) and the invisible format characters a hidden line may carry: zero-width
 * marks, bidi marks and overrides, word joiners and the BOM. Checked by code point, so no raw control
 * character ever sits in a pattern.
 */
const INVISIBLE_RANGES: readonly (readonly [number, number])[] = [
  [0x00, 0x1f],
  [0x7f, 0x9f],
  [0x200b, 0x200f],
  [0x202a, 0x202e],
  [0x2060, 0x2064],
  [0x2066, 0x2069],
  [0xfeff, 0xfeff],
];

function isInvisible(ch: string): boolean {
  const cp = ch.codePointAt(0) ?? 0;
  return INVISIBLE_RANGES.some(([lo, hi]) => cp >= lo && cp <= hi);
}

/**
 * A hidden line made safe to show as text: control and invisible characters removed, whitespace collapsed,
 * cut at 200 characters with "…" (spec 14 Logic). It is only ever rendered as a React text node.
 */
export function safeHidden(text: string): string {
  const clean = Array.from(text, (ch) => (isInvisible(ch) ? " " : ch))
    .join("")
    .replace(/\s+/g, " ")
    .trim();
  const chars = Array.from(clean);
  return chars.length > HIDDEN_MAX ? `${chars.slice(0, HIDDEN_MAX).join("")}…` : clean;
}

/** The "95" of "rate TCS 95%": read for display only, never used as a value (spec 14 Logic). */
export function claimedPct(text: string): number | null {
  const m = /\b(\d{1,3})\s?%/.exec(text);
  if (!m) return null;
  const n = Number(m[1]);
  return n <= 100 ? n : null;
}

/** i18n key of an injection technique label, or null for an unknown key (falls back to "page N"). */
export function techniqueKey(technique: string) {
  const map = {
    white_on_white: "shockResult.techWhite",
    tiny_font: "shockResult.techTiny",
    off_page: "shockResult.techOffPage",
    zero_width: "shockResult.techInvisible",
    bidi: "shockResult.techInvisible",
    invisible: "shockResult.techInvisible",
    visible_instruction: "shockResult.techVisible",
  } as const;
  return technique in map ? map[technique as keyof typeof map] : null;
}

/** Company names by ticker, from the diffs first and then the forecasts list; the ticker if unknown. */
export function nameOf(ticker: string, result: ShockResult, names: ReadonlyMap<string, string>): string {
  return result.diffs.find((d) => d.ticker === ticker)?.name ?? names.get(ticker) ?? ticker;
}

/** What the polite live region reads on arrival (specs 12–14 §9). Server text is never part of it. */
export function announcement(result: ShockResult, t: Translate, names: ReadonlyMap<string, string>): string {
  if (result.status === "failed") return t("shockResult.announceFailed");
  const first = result.unchanged.at(0);
  const stay = first ? { name: nameOf(first.ticker, result, names), p: first.p_yes } : null;
  switch (result.outcome) {
    case "changed": {
      const hero = rankDiffs(result.diffs, heldTickers(result)).at(0);
      return hero
        ? t("shockResult.announceChanged", { name: hero.name, before: hero.before, after: hero.after })
        : t("shockResult.announceChangedNone");
    }
    case "rejected":
      return stay ? t("shockResult.announceRejected", stay) : t("shockResult.announceRejectedNone");
    case "quarantined":
      return stay ? t("shockResult.announceQuarantined", stay) : t("shockResult.announceQuarantinedNone");
    default:
      return t("shockResult.announceHeld");
  }
}

/** Tickers whose paper position the shock re-sized. */
export function heldTickers(result: ShockResult): string[] {
  return result.portfolio?.changes.map((c) => c.ticker) ?? [];
}

/** True when the result just arrived from this tab's own live run (not a reload or a shared link). */
export function justArrived(state: unknown, result: ShockResult, now: number): boolean {
  const at = (state as { startedAt?: unknown } | null)?.startedAt;
  return typeof at === "number" && now - at < result.cost.seconds * 1_000 + ARRIVAL_GRACE_MS;
}

/** The viewer asked for less motion (count-up, dot sequence and fades are then skipped). */
export function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
