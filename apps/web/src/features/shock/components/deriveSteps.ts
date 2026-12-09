/**
 * Pure views over the live shock state: the seven rows of `StepList`, the progress counts and the
 * one-line story of the run (checking, real, stopped, held, broken). Words are added by the components.
 */
import type { Agent, Receipt, ShockStep } from "@/types";
import { SHOCK_STEPS } from "./constants";
import type { CheckView, LiveTurn, ShockLiveState, StepState } from "./shockReducer";

export interface StepView {
  key: ShockStep;
  /** 1-based position in the fixed order. */
  n: number;
  state: StepState;
  /** Server detail (English, as streamed), or null. */
  detail: string | null;
  ms: number | null;
  checks: CheckView[];
  /** New receipts, shown under `research` only. */
  receipts: Receipt[];
  activeAt: number | null;
  /** `debate` only: agents whose full turn is in, and the one typing now, for the current stock. */
  spoke: Agent[];
  typing: Agent | null;
  /** True when the run broke on our side during this step (spec 11 §6, "On error"). */
  broke: boolean;
}

/** The ticker the chat shows: the stock of the most recent turn (the last one first seen). */
export function currentTicker(live: ShockLiveState): string | null {
  const withTurns = live.tickers.filter((t) => t in live.turns && live.turns[t].length > 0);
  return withTurns.at(-1) ?? null;
}

function debateVoices(turns: LiveTurn[]): { spoke: Agent[]; typing: Agent | null } {
  const spoke: Agent[] = [];
  for (const t of turns) if (!t.typing && !spoke.includes(t.agent)) spoke.push(t.agent);
  const typing = turns.filter((t) => t.typing).at(-1)?.agent ?? null;
  return { spoke, typing };
}

/**
 * The seven rows in their fixed order. `null` gives the resting list of frame 10.
 * `broken` (a server `error`, or the GET said `failed`) turns the active step amber with `broke: true`;
 * later steps stay pending, never struck through.
 */
export function deriveSteps(live: ShockLiveState | null, broken = false): StepView[] {
  const ticker = live ? currentTicker(live) : null;
  const voices = live && ticker ? debateVoices(live.turns[ticker]) : { spoke: [], typing: null };
  return SHOCK_STEPS.map((key, i) => {
    const s = live?.steps[key];
    const breaksHere = broken && s?.state === "active";
    const isDebate = key === "debate" && s?.state === "active";
    return {
      key,
      n: i + 1,
      state: breaksHere ? "warn" : (s?.state ?? "pending"),
      detail: s?.detail ?? null,
      ms: s?.ms ?? null,
      checks: s?.checks ?? [],
      receipts: key === "research" && live ? live.receipts : [],
      activeAt: s?.activeAt ?? null,
      spoke: isDebate ? voices.spoke : [],
      typing: isDebate ? voices.typing : null,
      broke: breaksHere,
    };
  });
}

export interface StepCounts {
  /** 1-based number of the step running now, or of the last settled one when none runs. */
  current: number;
  done: number;
  running: number;
  toGo: number;
}

const SETTLED: readonly StepState[] = ["done", "fail", "warn", "skip"];

export function stepCounts(steps: readonly StepView[]): StepCounts {
  const done = steps.filter((s) => SETTLED.includes(s.state)).length;
  const running = steps.filter((s) => s.state === "active").length;
  const active = steps.find((s) => s.state === "active");
  return { current: active ? active.n : Math.max(done, 1), done, running, toGo: steps.length - done - running };
}

/** What the run says so far, for the column 2 sub-line and the header pill (spec 11 Logic 7). */
export type RunStory =
  | { kind: "checking" }
  | { kind: "real" }
  | { kind: "stopped"; n: number }
  | { kind: "held"; n: number }
  | { kind: "broken" };

export function runStory(steps: readonly StepView[]): RunStory {
  if (steps.some((s) => s.broke)) return { kind: "broken" };
  const failed = steps.find((s) => s.state === "fail");
  if (failed) return { kind: "stopped", n: failed.n };
  const warned = steps.find((s) => s.state === "warn");
  if (warned && steps.slice(warned.n).some((s) => s.state === "skip")) return { kind: "held", n: warned.n };
  const verify = steps.find((s) => s.key === "verify");
  return verify?.state === "done" ? { kind: "real" } : { kind: "checking" };
}

/** True when the run stopped before the team could speak, so the chat never starts. */
export function stoppedEarly(story: RunStory): boolean {
  return story.kind === "stopped" || story.kind === "held";
}
