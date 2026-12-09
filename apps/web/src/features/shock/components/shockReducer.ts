/**
 * Pure reducer for the Market Shock live stream (spec 11 §4–§5).
 * - Step states only move forward (pending → active → done | fail | warn | skip), so a replay is harmless.
 * - Every upsert is keyed (step, check key, receipt label, turn id, diff ticker): the same event twice is a no-op.
 * Events carry the arrival time `at` so "active for 10 s" can be shown without the reducer reading the clock.
 */
import type { Agent, Cost, Receipt, ShockDiff, ShockResult, ShockStep, Turn } from "@/types";
import { SHOCK_STEPS } from "./constants";

export type StepState = "pending" | "active" | "done" | "fail" | "warn" | "skip";
export type CheckState = "ok" | "fail" | "warn" | "pending";

/** `event: step` (api-contract §14). `tickers` may come with `research` (contract additions). */
export interface StepEvent {
  step: ShockStep;
  state: Exclude<StepState, "pending">;
  title: string;
  detail: string | null;
  ms: number | null;
  tickers?: string[];
}
/** `event: check`. */
export interface CheckEvent {
  step: ShockStep;
  key: string;
  state: CheckState;
  text: string;
  note: string | null;
}
/** `event: turn`, first as typing (id, agent, round only), then the full turn with the same id. */
export type TurnEvent =
  | { ticker: string; state: "typing"; turn: { id: string; agent: Agent; round: number } }
  | { ticker: string; state?: undefined; turn: Turn };
export interface ShockErrorEvent {
  code: string;
  detail: string;
}

/** Named SSE events and their `data`. */
interface ShockEventMap {
  step: StepEvent;
  check: CheckEvent;
  receipt: Receipt;
  turn: TurnEvent;
  diff: ShockDiff;
  portfolio: ShockResult["portfolio"];
  cost: Cost;
  done: ShockResult;
  error: ShockErrorEvent;
}

export type ShockEventName = keyof ShockEventMap;
/** The same map as a mapped type, so it fits `useSSE`'s `Record<string, unknown>` bound without an index signature. */
export type ShockEvents = { [K in ShockEventName]: ShockEventMap[K] };

/** One stream event as a reducer action. */
export type ShockAction = {
  [K in ShockEventName]: { type: K; data: ShockEvents[K]; at: number };
}[ShockEventName];

export interface CheckView {
  key: string;
  state: CheckState;
  text: string;
  note: string | null;
}
export interface StepLive {
  state: StepState;
  detail: string | null;
  ms: number | null;
  checks: CheckView[];
  /** When the step went active (event arrival time), for the "10 s…" counter. */
  activeAt: number | null;
}
export interface LiveTurn extends Turn {
  typing: boolean;
}

export interface ShockLiveState {
  steps: Record<ShockStep, StepLive>;
  /** New receipts only, in arrival order. */
  receipts: Receipt[];
  /** Stocks being re-thought, in first-seen order. */
  tickers: string[];
  /** Turns by ticker, in arrival order. */
  turns: Record<string, LiveTurn[]>;
  diffs: ShockDiff[];
  portfolio: ShockResult["portfolio"];
  cost: Cost | null;
  result: ShockResult | null;
  error: ShockErrorEvent | null;
}

const RANK: Record<StepState, number> = { pending: 0, active: 1, done: 2, fail: 2, warn: 2, skip: 2 };

export function initialShockState(): ShockLiveState {
  const steps = {} as Record<ShockStep, StepLive>;
  for (const key of SHOCK_STEPS) steps[key] = { state: "pending", detail: null, ms: null, checks: [], activeAt: null };
  return {
    steps,
    receipts: [],
    tickers: [],
    turns: {},
    diffs: [],
    portfolio: null,
    cost: null,
    result: null,
    error: null,
  };
}

function addTickers(list: string[], more: string[]): string[] {
  const fresh = more.filter((t, i) => !list.includes(t) && more.indexOf(t) === i);
  return fresh.length ? [...list, ...fresh] : list;
}

function applyStep(state: ShockLiveState, e: StepEvent, at: number): ShockLiveState {
  const cur = state.steps[e.step];
  if (RANK[e.state] <= RANK[cur.state]) return state; // replay, or a late event that would move backwards
  const next: StepLive = {
    ...cur,
    state: e.state,
    detail: e.detail ?? cur.detail,
    ms: e.ms ?? cur.ms,
    activeAt: e.state === "active" ? at : cur.activeAt,
  };
  return {
    ...state,
    steps: { ...state.steps, [e.step]: next },
    tickers: e.tickers ? addTickers(state.tickers, e.tickers) : state.tickers,
  };
}

function applyCheck(state: ShockLiveState, e: CheckEvent): ShockLiveState {
  const step = state.steps[e.step];
  const view: CheckView = { key: e.key, state: e.state, text: e.text, note: e.note };
  const i = step.checks.findIndex((c) => c.key === e.key);
  if (i >= 0) {
    const old = step.checks[i];
    // A settled check never goes back to pending; an identical one changes nothing.
    if (e.state === "pending" && old.state !== "pending") return state;
    if (old.state === e.state && old.text === e.text && old.note === e.note) return state;
  }
  const checks = i >= 0 ? step.checks.map((c, j) => (j === i ? view : c)) : [...step.checks, view];
  return { ...state, steps: { ...state.steps, [e.step]: { ...step, checks } } };
}

function applyTurn(state: ShockLiveState, e: TurnEvent): ShockLiveState {
  const list = state.turns[e.ticker] ?? [];
  const i = list.findIndex((t) => t.id === e.turn.id);
  let turn: LiveTurn;
  if (e.state === "typing") {
    if (i >= 0) return state; // typing never replaces a bubble, typing or full
    turn = { ...e.turn, text: "", claim_ids: [], receipts: [], typing: true };
  } else {
    if (i >= 0 && !list[i].typing) return state; // the full turn is already shown
    turn = { ...e.turn, typing: false };
  }
  const turns = i >= 0 ? list.map((t, j) => (j === i ? turn : t)) : [...list, turn];
  return {
    ...state,
    tickers: addTickers(state.tickers, [e.ticker]),
    turns: { ...state.turns, [e.ticker]: turns },
  };
}

/** Apply one stream event. Unknown or repeated events return the same state object. */
export function shockReducer(state: ShockLiveState, action: ShockAction): ShockLiveState {
  switch (action.type) {
    case "step":
      return applyStep(state, action.data, action.at);
    case "check":
      return applyCheck(state, action.data);
    case "receipt":
      if (state.receipts.some((r) => r.label === action.data.label)) return state;
      return { ...state, receipts: [...state.receipts, { ...action.data, is_new: true }] };
    case "turn":
      return applyTurn(state, action.data);
    case "diff": {
      const i = state.diffs.findIndex((d) => d.ticker === action.data.ticker);
      const diffs = i >= 0 ? state.diffs.map((d, j) => (j === i ? action.data : d)) : [...state.diffs, action.data];
      return { ...state, diffs };
    }
    case "portfolio":
      return { ...state, portfolio: action.data };
    case "cost":
      return { ...state, cost: action.data };
    case "done":
      return { ...state, result: action.data, cost: action.data.cost };
    case "error":
      return { ...state, error: action.data };
  }
}

/** Replay a recorded list of events from a fresh state (tests and the fixtures' sanity check). */
export function replay(actions: readonly ShockAction[], from: ShockLiveState = initialShockState()): ShockLiveState {
  return actions.reduce(shockReducer, from);
}
