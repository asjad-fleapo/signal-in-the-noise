import { describe, expect, it } from "vitest";
import { FAKE, FULL, HEALTH, RATE_HIKE, RUNS, TRICK, run } from "./__fixtures__/behind";
import { lastRuns, runOutcome, runTarget, runningFull, sourceCells } from "./model";

describe("runs table rows (spec 19 §5 rule 9)", () => {
  it.each([
    [FULL, "ok", "behind.outDone", { done: 40, total: 40 }],
    [run({ status: "partial", stocks_done: 38 }), "trick", "behind.outPartial", { done: 38, total: 40 }],
    [run({ status: "failed" }), "bad", "behind.outFailed", undefined],
    [run({ status: "running", stocks_done: 12 }), "wait", "behind.outRunning", { done: 12, total: 40 }],
    [run({ status: "queued", stocks_done: 0 }), "wait", "behind.outRunning", { done: 0, total: 40 }],
    [RATE_HIKE, "ok", "behind.outReal", { n: 4 }],
    [FAKE, "bad", "behind.outFake", undefined],
    [TRICK, "trick", "behind.outTrick", undefined],
  ])("labels %# with an icon and words", (r, tone, key, vars) => {
    const out = runOutcome(r);
    expect(out.tone).toBe(tone);
    expect(out.key).toBe(key);
    expect(out.vars).toEqual(vars);
    expect(out.icon).toMatch(/^i-/);
  });

  it("labels a held shock and a shock row with no summary yet", () => {
    const held = run({
      kind: "shock",
      shock: { id: "shk_1", title: "T", outcome: "held", stopped_at: null, stocks_rethought: 0 },
    });
    expect(runOutcome(held).key).toBe("behind.outHeld");
    expect(runOutcome({ ...RATE_HIKE, shock: undefined, status: "running" }).key).toBe("behind.outRunning");
  });

  it("opens the report card for a full run and the shock page for a shock", () => {
    expect(runTarget(FULL)).toBe("/report-card");
    expect(runTarget(RATE_HIKE)).toBe("/shock/shk_0003");
    expect(runTarget({ ...RATE_HIKE, shock: undefined })).toBeNull();
  });

  it("keeps the newest four, oldest first", () => {
    expect(lastRuns(RUNS.runs).map((r) => r.id)).toEqual([7, 8, 9, 10]);
    expect(lastRuns([...RUNS.runs, run({ id: 6 })]).map((r) => r.id)).toEqual([7, 8, 9, 10]);
    expect(lastRuns(RUNS.runs, 2).map((r) => r.id)).toEqual([9, 10]);
  });

  it("finds a full run that is still going, never a shock", () => {
    expect(runningFull(RUNS.runs)).toBeNull();
    const going = run({ id: 11, status: "running" });
    expect(runningFull([{ ...RATE_HIKE, status: "running" }, going])).toBe(going);
    expect(runningFull([run({ id: 12, status: "queued" })])?.id).toBe(12);
  });
});

describe("data source cells (spec 19 §5 rule 12)", () => {
  it("shows all four sources in order, with n/a for one /health has not reported", () => {
    const cells = sourceCells(HEALTH.data_sources);
    expect(cells.map((c) => c.key)).toEqual(["prices", "filings", "rbi", "news"]);
    expect(cells.map((c) => c.status.key)).toEqual([
      "behind.srcDelayed",
      "behind.srcSnapshot",
      "behind.srcDown",
      "behind.srcNone",
    ]);
    expect(cells[0].at).toBe("2026-12-09T10:00:00+00:00");
    expect(cells[2].note).toBe("RBI site did not answer");
    expect(cells[3].at).toBeNull();
  });

  it("calls a fresh non-price source fresh and a stale one old", () => {
    const cells = sourceCells([
      { key: "news", label: "News", last_fetched_at: "2026-12-09T10:00:00Z", status: "ok", note: null },
      { key: "rbi", label: "RBI", last_fetched_at: "2026-12-09T09:00:00Z", status: "stale", note: null },
    ]);
    expect(cells[3].status.key).toBe("behind.srcFresh");
    expect(cells[2].status.key).toBe("behind.srcOld");
    expect(sourceCells(undefined).every((c) => c.status.key === "behind.srcNone")).toBe(true);
  });
});
