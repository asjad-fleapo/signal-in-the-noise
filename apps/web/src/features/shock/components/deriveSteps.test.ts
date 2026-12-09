import { describe, expect, it } from "vitest";
import { FAKE_FRAUD, RATE_HIKE, type Recorded, TRICK_PDF } from "./__fixtures__/shockEvents";
import { currentTicker, deriveSteps, runStory, stepCounts, stoppedEarly } from "./deriveSteps";
import { type ShockAction, initialShockState, replay } from "./shockReducer";

const upTo = (events: readonly Recorded[], n: number) =>
  replay(events.slice(0, n).map((e) => ({ type: e.event, data: e.data, at: e.t }) as ShockAction));
const indexOf = (events: readonly Recorded[], pred: (e: Recorded) => boolean) => events.findIndex(pred) + 1;

describe("deriveSteps", () => {
  it("without a run gives the seven resting steps, numbered in the fixed order", () => {
    const steps = deriveSteps(null);
    expect(steps.map((s) => [s.n, s.key, s.state])).toEqual([
      [1, "received", "pending"],
      [2, "scan", "pending"],
      [3, "verify", "pending"],
      [4, "research", "pending"],
      [5, "debate", "pending"],
      [6, "judge", "pending"],
      [7, "risk", "pending"],
    ]);
    expect(stepCounts(steps)).toEqual({ current: 1, done: 0, running: 0, toGo: 7 });
    expect(runStory(steps)).toEqual({ kind: "checking" });
  });

  it("mid-debate: receipts under step 4, who spoke and who is typing under step 5", () => {
    const n = indexOf(RATE_HIKE, (e) => e.event === "turn" && e.data.turn.id === "t_hdfc_bull_1");
    const live = upTo(RATE_HIKE, n);
    const steps = deriveSteps(live);
    const research = steps[3];
    const debate = steps[4];
    expect(research.receipts.map((r) => r.label)).toEqual(["S7"]);
    expect(debate).toMatchObject({ state: "active", spoke: ["bear", "skeptic"], typing: "bull" });
    expect(steps.filter((s) => s.key !== "debate").every((s) => s.spoke.length === 0 && s.typing === null)).toBe(true);
    expect(stepCounts(steps)).toEqual({ current: 5, done: 4, running: 1, toGo: 2 });
    expect(runStory(steps)).toEqual({ kind: "real" });
    expect(currentTicker(live)).toBe("HDFCBANK");
  });

  it("the chat follows the stock of the latest turn", () => {
    const n = indexOf(RATE_HIKE, (e) => e.event === "turn" && e.data.ticker === "ICICIBANK");
    expect(currentTicker(upTo(RATE_HIKE, n))).toBe("ICICIBANK");
    expect(currentTicker(initialShockState())).toBeNull();
  });

  it("a stop reads 'stopped at step N'", () => {
    const fraud = deriveSteps(upTo(FAKE_FRAUD, FAKE_FRAUD.length));
    expect(runStory(fraud)).toEqual({ kind: "stopped", n: 3 });
    expect(stepCounts(fraud)).toEqual({ current: 7, done: 7, running: 0, toGo: 0 });
    expect(runStory(deriveSteps(upTo(TRICK_PDF, TRICK_PDF.length)))).toEqual({ kind: "stopped", n: 2 });
    expect(stoppedEarly({ kind: "stopped", n: 2 })).toBe(true);
    expect(stoppedEarly({ kind: "real" })).toBe(false);
  });

  it("a warn followed by skips is 'held'; a warn that carries on is not", () => {
    const warnAt = (skips: boolean): Recorded[] => [
      { event: "step", t: 0, data: { step: "verify", state: "warn", title: "v", detail: "not sure", ms: 10 } },
      ...(skips
        ? [
            {
              event: "step" as const,
              t: 1,
              data: { step: "research" as const, state: "skip" as const, title: "r", detail: null, ms: null },
            },
          ]
        : []),
    ];
    expect(runStory(deriveSteps(upTo(warnAt(true), 2)))).toEqual({ kind: "held", n: 3 });
    expect(stoppedEarly({ kind: "held", n: 3 })).toBe(true);
    expect(runStory(deriveSteps(upTo(warnAt(false), 1)))).toEqual({ kind: "checking" });
  });

  it("a break turns the active step amber with broke, later steps stay pending", () => {
    const n = indexOf(RATE_HIKE, (e) => e.event === "step" && e.data.step === "judge");
    const steps = deriveSteps(upTo(RATE_HIKE, n), true);
    expect(steps[5]).toMatchObject({ key: "judge", state: "warn", broke: true });
    expect(steps[6].state).toBe("pending");
    expect(runStory(steps)).toEqual({ kind: "broken" });
  });
});
