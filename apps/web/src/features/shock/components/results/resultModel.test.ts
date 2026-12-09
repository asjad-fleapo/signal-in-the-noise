import { afterEach, describe, expect, it, vi } from "vitest";
import shockResult from "@/i18n/strings/shockResult";
import { FAKE, HELD, HIDDEN_LINE, REAL, TRICK, diff, result, translator } from "./__fixtures__/results";
import {
  ARRIVAL_GRACE_MS,
  HIDDEN_MAX,
  announcement,
  claimedPct,
  heldTickers,
  justArrived,
  nameOf,
  positionFill,
  prefersReducedMotion,
  rankDiffs,
  reasonChecks,
  resultSteps,
  runTime,
  safeHidden,
  sectorFill,
  stoppedStep,
  techniqueKey,
} from "./resultModel";

const en = shockResult.en;
const t = translator("en");
const states = (r: typeof REAL) => resultSteps(r, t, "en").map((s) => s.state);
const NO_NAMES = new Map<string, string>();

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("resultSteps: the checklist from the result alone", () => {
  it("real news: all seven done, the reasons under 'Is it real?', the new receipt under research", () => {
    const steps = resultSteps(REAL, t, "en");
    expect(steps.map((s) => s.state)).toEqual(Array(7).fill("done"));
    expect(steps[2].checks.map((c) => c.state)).toEqual(["ok", "ok", "ok"]);
    expect(steps[3].receipts.map((r) => r.label)).toEqual(["S7"]);
    expect(steps[3].detail).toBeNull();
    expect(steps[1].detail).toBe(en.detailScanClean);
    expect(steps[4].detail).toBe("Re-thought 4 stocks");
    expect(steps[5].detail).toBe("New chances for 4 stocks");
    expect(steps[6].detail).toBe(en.detailRiskOk);
    expect(steps[0].detail).toMatch(/IST · link$/);
  });

  it("fake: 1–2 done, 3 failed with 'Stopped here' and red checks, 4–7 skipped", () => {
    const steps = resultSteps(FAKE, t, "en");
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "fail", "skip", "skip", "skip", "skip"]);
    expect(steps[2].detail).toBe(en.stoppedHere);
    expect(steps[2].checks.every((c) => c.state === "fail" && c.note === null)).toBe(true);
    expect(steps[3].receipts).toEqual([]);
    expect(steps[0].detail).toMatch(/pasted text$/);
  });

  it("trick: step 2 amber, its reasons amber (unsafe, not false), the last one says 'Stopped here'", () => {
    const steps = resultSteps(TRICK, t, "en");
    expect(steps.map((s) => s.state)).toEqual(["done", "warn", "skip", "skip", "skip", "skip", "skip"]);
    expect(steps[1].checks.map((c) => c.state)).toEqual(["warn", "warn"]);
    expect(steps[1].checks.map((c) => c.note)).toEqual([null, en.stoppedHere]);
    expect(steps[2].checks).toEqual([]);
    expect(steps[0].detail).toMatch(/PDF$/);
  });

  it("held: step 3 amber; an unsure check stays amber", () => {
    const steps = resultSteps(HELD, t, "en");
    expect(steps[2].state).toBe("warn");
    expect(steps[2].checks.map((c) => c.state)).toEqual(["fail", "warn"]);
  });

  it("an amber stop with no reasons keeps 'Stopped here' as its detail", () => {
    const steps = resultSteps({ ...HELD, item: { ...HELD.item, reasons: [] } }, t, "en");
    expect(steps[2].detail).toBe(en.stoppedHere);
  });

  it("a broken run: the step reached fails with the error words, later steps stay pending", () => {
    expect(states({ ...REAL, status: "failed", stopped_at: "debate" })).toEqual([
      "done",
      "done",
      "done",
      "done",
      "fail",
      "pending",
      "pending",
    ]);
    const last = resultSteps({ ...REAL, status: "failed" }, t, "en").at(-1);
    expect(last?.state).toBe("fail");
    expect(last?.detail).toBe(en.detailFailed);
  });

  it("real with nothing moved, no new receipt and nothing held", () => {
    const steps = resultSteps(result({ outcome: "changed" }), t, "en");
    expect(steps[3].detail).toBe(en.detailNoReceipts);
    expect(steps[4].detail).toBe(en.detailNone);
    expect(steps[5].detail).toBe(en.detailNone);
    expect(steps[6].detail).toBe(en.detailRiskNone);
    expect(steps[0].detail).toMatch(/pasted text$/);
  });

  it("risk says so when a share is over its limit", () => {
    const over = {
      ...REAL,
      portfolio: { changes: [{ ticker: "X", from_pct: 9, to_pct: 11 }], sector: [], stress_rerun: false },
    };
    expect(resultSteps(over, t, "en")[6].detail).toBe(en.detailRiskOver);
    const sector = {
      ...REAL,
      portfolio: {
        changes: [],
        sector: [{ name: "Banking", from_pct: 30, to_pct: 31, limit_pct: 30 }],
        stress_rerun: true,
      },
    };
    expect(resultSteps(sector, t, "en")[6].detail).toBe(en.detailRiskOver);
  });

  it("Hindi details come from the Hindi table", () => {
    expect(resultSteps(REAL, translator("hi"), "hi")[1].detail).toBe(shockResult.hi.detailScanClean);
  });
});

describe("small views", () => {
  it("stoppedStep is the 1-based step, or null", () => {
    expect(stoppedStep(REAL)).toBeNull();
    expect(stoppedStep(FAKE)).toBe(3);
    expect(stoppedStep(TRICK)).toBe(2);
  });

  it("reasonChecks maps ok / not ok / unsure", () => {
    expect(reasonChecks(HELD).map((c) => c.state)).toEqual(["fail", "warn"]);
    expect(reasonChecks({ ...REAL }).map((c) => c.key)).toEqual(["reason_0", "reason_1", "reason_2"]);
  });

  it("runTime reads 'under 1 s' below a second and whole seconds above", () => {
    expect(runTime(0.3, t)).toBe(en.underSecond);
    expect(runTime(37.6, t)).toBe("38 s");
  });

  it("rankDiffs: biggest move first, then the held stock, then A–Z; unmoved rows dropped", () => {
    expect(rankDiffs(REAL.diffs, []).map((d) => d.ticker)).toEqual(["HDFCBANK", "ICICIBANK", "TCS", "RELIANCE"]);
    const tie = [diff("B", "B", 50, 46), diff("C", "C", 50, 54), diff("A", "A", 50, 46), diff("Z", "Z", 50, 50)];
    expect(rankDiffs(tie, ["C"]).map((d) => d.ticker)).toEqual(["C", "A", "B"]);
    expect(heldTickers(REAL)).toEqual(["HDFCBANK"]);
    expect(heldTickers(FAKE)).toEqual([]);
  });

  it("meter fills: position on 0–limit, sector on 0–120% of its limit, clamped", () => {
    expect(positionFill(6)).toBe(60);
    expect(positionFill(30)).toBe(100);
    expect(sectorFill(27, 30)).toBeCloseTo(75);
    expect(sectorFill(-5, 30)).toBe(0);
    expect(sectorFill(10, 0)).toBe(0);
  });

  it("nameOf: diffs, then forecasts, then the ticker", () => {
    expect(nameOf("HDFCBANK", REAL, NO_NAMES)).toBe("HDFC Bank");
    expect(nameOf("RELIANCE", FAKE, new Map([["RELIANCE", "Reliance"]]))).toBe("Reliance");
    expect(nameOf("INFY", HELD, NO_NAMES)).toBe("INFY");
  });
});

describe("the hidden line is made inert text", () => {
  it("strips control, zero-width and bidi characters and collapses space", () => {
    expect(safeHidden("a\u0000b​c‮ d\n\te﻿")).toBe("a b c d e");
  });

  it("cuts at 200 characters with an ellipsis", () => {
    const long = "x".repeat(HIDDEN_MAX + 50);
    const out = safeHidden(long);
    expect(out).toHaveLength(HIDDEN_MAX + 1);
    expect(out.endsWith("…")).toBe(true);
    expect(safeHidden(HIDDEN_LINE)).toBe(HIDDEN_LINE);
  });

  it("claimedPct reads 'NN%' for display only", () => {
    expect(claimedPct(HIDDEN_LINE)).toBe(95);
    expect(claimedPct("rate it 250%")).toBeNull();
    expect(claimedPct("no number")).toBeNull();
  });

  it("technique keys map to words; unknown ones give null", () => {
    expect(techniqueKey("white_on_white")).toBe("shockResult.techWhite");
    expect(techniqueKey("zero_width")).toBe("shockResult.techInvisible");
    expect(techniqueKey("something_else")).toBeNull();
  });
});

describe("announcement", () => {
  it("states each outcome without server text", () => {
    expect(announcement(REAL, t, NO_NAMES)).toBe("Real news. HDFC Bank chance went from 62 to 54 out of 100.");
    expect(announcement(FAKE, t, new Map([["RELIANCE", "Reliance"]]))).toBe(
      "Fake or hype. Nothing changed. Reliance stays at 58 out of 100.",
    );
    expect(announcement(TRICK, t, NO_NAMES)).toBe(
      "Trick hidden in document. File locked away. TCS stays at 47 out of 100.",
    );
    expect(announcement(HELD, t, NO_NAMES)).toBe(en.announceHeld);
    expect(announcement({ ...REAL, status: "failed" }, t, NO_NAMES)).toBe(en.announceFailed);
  });

  it("has a short form when no stock was named or moved", () => {
    expect(announcement({ ...REAL, diffs: [] }, t, NO_NAMES)).toBe(en.announceChangedNone);
    expect(announcement({ ...FAKE, unchanged: [] }, t, NO_NAMES)).toBe(en.announceRejectedNone);
    expect(announcement({ ...TRICK, unchanged: [] }, t, NO_NAMES)).toBe(en.announceQuarantinedNone);
  });
});

describe("arrival and motion", () => {
  it("justArrived only for this tab's own recent run", () => {
    const now = 1_000_000;
    expect(justArrived({ startedAt: now - 5_000 }, REAL, now)).toBe(true);
    expect(justArrived({ startedAt: now - 38_000 - ARRIVAL_GRACE_MS - 1 }, REAL, now)).toBe(false);
    expect(justArrived(null, REAL, now)).toBe(false);
    expect(justArrived({ startedAt: "x" }, REAL, now)).toBe(false);
  });

  it("prefersReducedMotion reads the media query, and is false without matchMedia", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduce") }));
    expect(prefersReducedMotion()).toBe(true);
    vi.stubGlobal("matchMedia", undefined);
    expect(prefersReducedMotion()).toBe(false);
  });
});
