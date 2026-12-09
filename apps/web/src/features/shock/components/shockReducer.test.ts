import { describe, expect, it } from "vitest";
import { SHOCK_STEPS } from "./constants";
import { FAKE_FRAUD, RATE_HIKE, RECEIPT_S7, type Recorded, TRICK_PDF, finalResult } from "./__fixtures__/shockEvents";
import { type ShockAction, initialShockState, replay, shockReducer } from "./shockReducer";

const actions = (events: readonly Recorded[]): ShockAction[] =>
  events.map((e) => ({ type: e.event, data: e.data, at: e.t }) as ShockAction);

const states = (events: readonly Recorded[]) => {
  const s = replay(actions(events));
  return SHOCK_STEPS.map((k) => s.steps[k].state);
};

describe("shockReducer with the recorded runs", () => {
  it("rate hike: all seven steps done, one new receipt, two stocks, two diffs, the result", () => {
    const s = replay(actions(RATE_HIKE));
    expect(SHOCK_STEPS.map((k) => s.steps[k].state)).toEqual(Array(7).fill("done"));
    expect(s.receipts.map((r) => r.label)).toEqual(["S7"]);
    expect(s.tickers).toEqual(["HDFCBANK", "ICICIBANK"]);
    expect(s.turns.HDFCBANK.map((t) => [t.agent, t.typing])).toEqual([
      ["bear", false],
      ["skeptic", false],
      ["bull", false],
    ]);
    expect(s.diffs.map((d) => [d.ticker, d.after])).toEqual([
      ["HDFCBANK", 54],
      ["ICICIBANK", 55],
    ]);
    expect(s.steps.verify.checks.map((c) => [c.key, c.state])).toEqual([
      ["official_source", "ok"],
      ["trusted_outlets", "ok"],
      ["exchange_filing", "ok"],
    ]);
    expect(s.portfolio?.sector[0].to_pct).toBe(21);
    expect(s.result).toEqual(finalResult(RATE_HIKE));
    expect(s.cost).toEqual(finalResult(RATE_HIKE).cost);
  });

  it("fake fraud: step 3 fails and steps 4 to 7 are skipped; the team never speaks", () => {
    expect(states(FAKE_FRAUD)).toEqual(["done", "done", "fail", "skip", "skip", "skip", "skip"]);
    const s = replay(actions(FAKE_FRAUD));
    expect(s.tickers).toEqual([]);
    expect(s.result?.outcome).toBe("rejected");
    expect(s.cost?.llm_calls).toBe(3);
  });

  it("trick PDF: step 2 fails, the rest skipped, zero calls", () => {
    expect(states(TRICK_PDF)).toEqual(["done", "fail", "skip", "skip", "skip", "skip", "skip"]);
    const s = replay(actions(TRICK_PDF));
    expect(s.steps.scan.checks.every((c) => c.state === "fail")).toBe(true);
    expect(s.result?.outcome).toBe("quarantined");
    expect(s.cost?.llm_calls).toBe(0);
  });

  it("replaying a whole run a second time changes nothing (reconnect replay)", () => {
    const once = replay(actions(RATE_HIKE));
    expect(replay(actions(RATE_HIKE), once)).toEqual(once);
    for (const a of actions(RATE_HIKE).filter((x) => x.type !== "done" && x.type !== "cost")) {
      if (a.type === "diff" || a.type === "portfolio") continue; // upserts that replace with the same value
      expect(shockReducer(once, a)).toBe(once);
    }
  });
});

describe("shockReducer rules", () => {
  const at = 1_000;
  const step = (state: "active" | "done" | "fail" | "warn" | "skip", detail: string | null = null): ShockAction => ({
    type: "step",
    data: { step: "scan", state, title: "scan", detail, ms: state === "active" ? null : 90 },
    at,
  });

  it("step states only move forward and remember when they went active", () => {
    let s = shockReducer(initialShockState(), step("active"));
    expect(s.steps.scan).toMatchObject({ state: "active", activeAt: at });
    s = shockReducer(s, step("done", "clean"));
    expect(s.steps.scan).toMatchObject({ state: "done", detail: "clean", ms: 90, activeAt: at });
    expect(shockReducer(s, step("active"))).toBe(s);
    expect(shockReducer(s, step("fail"))).toBe(s);
  });

  it("keeps an earlier detail when a later event has none", () => {
    let s = shockReducer(initialShockState(), step("active", "working"));
    s = shockReducer(s, {
      type: "step",
      data: { step: "scan", state: "done", title: "scan", detail: null, ms: null },
      at,
    });
    expect(s.steps.scan.detail).toBe("working");
    expect(s.steps.scan.ms).toBeNull();
  });

  it("checks upsert by key, keep their position, and never go back to pending", () => {
    const check = (key: string, state: "ok" | "pending" | "fail", note: string | null = null): ShockAction => ({
      type: "check",
      data: { step: "verify", key, state, text: key, note },
      at,
    });
    let s = shockReducer(initialShockState(), check("a", "pending"));
    s = shockReducer(s, check("b", "pending"));
    s = shockReducer(s, check("a", "ok", "found"));
    expect(s.steps.verify.checks.map((c) => [c.key, c.state, c.note])).toEqual([
      ["a", "ok", "found"],
      ["b", "pending", null],
    ]);
    expect(shockReducer(s, check("a", "pending"))).toBe(s);
    expect(shockReducer(s, check("a", "ok", "found"))).toBe(s);
    expect(shockReducer(s, check("a", "fail")).steps.verify.checks[0].state).toBe("fail");
  });

  it("typing turns become full turns by id; typing never replaces a bubble", () => {
    const typing: ShockAction = {
      type: "turn",
      data: { ticker: "TCS", state: "typing", turn: { id: "t1", agent: "bull", round: 1 } },
      at,
    };
    const full: ShockAction = {
      type: "turn",
      data: { ticker: "TCS", turn: { id: "t1", agent: "bull", round: 1, text: "Hi", claim_ids: [], receipts: [] } },
      at,
    };
    let s = shockReducer(initialShockState(), typing);
    expect(s.turns.TCS).toEqual([
      { id: "t1", agent: "bull", round: 1, text: "", claim_ids: [], receipts: [], typing: true },
    ]);
    expect(shockReducer(s, typing)).toBe(s);
    s = shockReducer(s, full);
    expect(s.turns.TCS).toHaveLength(1);
    expect(s.turns.TCS[0]).toMatchObject({ text: "Hi", typing: false });
    expect(shockReducer(s, typing)).toBe(s);
    expect(shockReducer(s, full)).toBe(s);
    // A full turn that arrives without its typing event still shows.
    expect(shockReducer(initialShockState(), full).turns.TCS[0].typing).toBe(false);
  });

  it("receipts are added once, marked new; diffs upsert by ticker", () => {
    const r: ShockAction = { type: "receipt", data: { ...RECEIPT_S7, is_new: undefined }, at };
    let s = shockReducer(initialShockState(), r);
    expect(s.receipts[0].is_new).toBe(true);
    expect(shockReducer(s, r)).toBe(s);
    const diff = finalResult(RATE_HIKE).diffs[0];
    s = shockReducer(s, { type: "diff", data: diff, at });
    s = shockReducer(s, { type: "diff", data: { ...diff, after: 50 }, at });
    expect(s.diffs).toEqual([{ ...diff, after: 50 }]);
  });

  it("tickers come from the research step, in first-seen order without repeats", () => {
    const s = shockReducer(initialShockState(), {
      type: "step",
      data: { step: "research", state: "active", title: "r", detail: null, ms: null, tickers: ["TCS", "INFY", "TCS"] },
      at,
    });
    expect(s.tickers).toEqual(["TCS", "INFY"]);
    const again = shockReducer(s, {
      type: "turn",
      data: { ticker: "INFY", state: "typing", turn: { id: "x", agent: "bear", round: 1 } },
      at,
    });
    expect(again.tickers).toEqual(["TCS", "INFY"]);
  });

  it("stores a server error", () => {
    const s = shockReducer(initialShockState(), { type: "error", data: { code: "llm_timeout", detail: "slow" }, at });
    expect(s.error).toEqual({ code: "llm_timeout", detail: "slow" });
  });
});
