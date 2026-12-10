/**
 * Geometry of the agent timeline (spec 19 §3 and §5 rules 6-7): seven fixed lanes, bars placed linearly from 0 to
 * the stock's total time, and a box around lanes that ran side by side. Pure, so the drawing is tested without a DOM.
 */
import type { Run } from "@/types";

export type Stage = NonNullable<Run["stages"]>[number];

/** The seven lanes, top to bottom. */
export const LANES = ["research", "bull", "bear", "skeptic", "checker", "judge", "explain"] as const;
export type Lane = (typeof LANES)[number];

/** The run's agent names → lanes. The verifier is shown as "Checker"; unknown agents are left out. */
const AGENT_LANE: Readonly<Record<string, Lane>> = {
  research: "research",
  bull: "bull",
  bear: "bear",
  skeptic: "skeptic",
  verifier: "checker",
  checker: "checker",
  judge: "judge",
  explainer: "explain",
  explain: "explain",
};

/** Fixed sizes of the 596×204 drawing. */
export const GEO = {
  width: 596,
  height: 204,
  labelW: 104,
  plotW: 470,
  top: 6,
  pitch: 24.5,
  barH: 18,
  /** Two bars "ran side by side" when they overlap by more than this. */
  overlapMs: 200,
  /** A duration label whose bar ends past this share of the plot moves to the bar's left. */
  flipAt: 0.8,
  /** Thinnest bar drawn, so a very short stage is still visible. */
  minBarW: 2,
} as const;

const LABEL_GAP = 4;
const BOX_PAD = 3.5;

export interface Bar {
  x: number;
  w: number;
  startMs: number;
  endMs: number;
  cached: boolean;
}

export interface LaneRow {
  lane: Lane;
  y: number;
  bars: Bar[];
  /** Summed stage time in this lane. */
  ms: number;
  calls: number;
  /** True when any of the lane's stages was answered from the cache. */
  cached: boolean;
  /** Where the duration label goes, or null when the lane has no stage. */
  label: { x: number; anchor: "start" | "end" } | null;
}

export interface Timeline {
  rows: LaneRow[];
  /** Clock time: the latest end of any stage. */
  totalMs: number;
  /** Agent time: every stage's `ms` added up. */
  agentMs: number;
  /** Agent time minus clock time: what running side by side saved (never below 0). */
  savedMs: number;
  calls: number;
  /** Lanes that overlapped another lane by more than `GEO.overlapMs`. */
  parallel: Lane[];
  /** The dashed box around the parallel lanes, or null. */
  box: { x: number; y: number; w: number; h: number } | null;
}

/** The lane an agent name is drawn in, or null for an agent this chart does not show. */
export function laneOf(agent: string): Lane | null {
  return AGENT_LANE[agent] ?? null;
}

/** Tickers that have stages, in first-seen order. */
export function tickersOf(stages: readonly Stage[]): string[] {
  const seen: string[] = [];
  for (const s of stages) if (s.ticker && !seen.includes(s.ticker)) seen.push(s.ticker);
  return seen;
}

/** Stages of one ticker that belong to a lane. */
export function stagesFor(stages: readonly Stage[], ticker: string): Stage[] {
  return stages.filter((s) => s.ticker === ticker && laneOf(s.agent) !== null);
}

function overlap(a: Bar, b: Bar): number {
  return Math.min(a.endMs, b.endMs) - Math.max(a.startMs, b.startMs);
}

/** Lanes whose bars overlap a bar in another lane by more than `GEO.overlapMs` (rule 7). */
function parallelLanes(rows: readonly LaneRow[]): Lane[] {
  const out = new Set<Lane>();
  rows.forEach((a, i) => {
    rows.slice(i + 1).forEach((b) => {
      if (a.bars.some((x) => b.bars.some((y) => overlap(x, y) > GEO.overlapMs))) {
        out.add(a.lane);
        out.add(b.lane);
      }
    });
  });
  return LANES.filter((l) => out.has(l));
}

/** Lay out one ticker's stages (already filtered with `stagesFor`). */
export function buildTimeline(stages: readonly Stage[]): Timeline {
  const totalMs = stages.reduce((m, s) => Math.max(m, s.started_ms + s.ms), 0);
  const agentMs = stages.reduce((sum, s) => sum + s.ms, 0);
  const scale = totalMs > 0 ? GEO.plotW / totalMs : 0;
  const flipX = GEO.labelW + GEO.flipAt * GEO.plotW;

  const rows: LaneRow[] = LANES.map((lane, i) => {
    const own = stages.filter((s) => laneOf(s.agent) === lane).sort((a, b) => a.started_ms - b.started_ms);
    const bars: Bar[] = own.map((s) => ({
      x: GEO.labelW + s.started_ms * scale,
      w: Math.max(s.ms * scale, GEO.minBarW),
      startMs: s.started_ms,
      endMs: s.started_ms + s.ms,
      cached: s.cached,
    }));
    let label: LaneRow["label"] = null;
    if (bars.length > 0) {
      const end = Math.max(...bars.map((b) => b.x + b.w));
      const start = Math.min(...bars.map((b) => b.x));
      label = end > flipX ? { x: start - LABEL_GAP, anchor: "end" } : { x: end + LABEL_GAP, anchor: "start" };
    }
    return {
      lane,
      y: GEO.top + i * GEO.pitch,
      bars,
      ms: own.reduce((sum, s) => sum + s.ms, 0),
      calls: own.reduce((sum, s) => sum + s.calls, 0),
      cached: own.some((s) => s.cached),
      label,
    };
  });

  const parallel = parallelLanes(rows);
  let box: Timeline["box"] = null;
  if (parallel.length > 0) {
    const inBox = rows.filter((r) => parallel.includes(r.lane));
    const bars = inBox.flatMap((r) => r.bars);
    const x = Math.min(...bars.map((b) => b.x)) - LABEL_GAP;
    const right = Math.max(...bars.map((b) => b.x + b.w)) + LABEL_GAP;
    const top = Math.min(...inBox.map((r) => r.y)) - BOX_PAD;
    const bottom = Math.max(...inBox.map((r) => r.y)) + GEO.barH + BOX_PAD;
    box = { x, y: top, w: right - x, h: bottom - top };
  }

  return {
    rows,
    totalMs,
    agentMs,
    savedMs: Math.max(agentMs - totalMs, 0),
    calls: stages.reduce((sum, s) => sum + s.calls, 0),
    parallel,
    box,
  };
}
