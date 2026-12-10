import { describe, expect, it } from "vitest";
import { HDFC_STAGES, TCS_STAGES } from "./__fixtures__/behind";
import { GEO, LANES, buildTimeline, laneOf, stagesFor, tickersOf } from "./timeline";

describe("timeline geometry (spec 19 §3, §5 rules 6-7)", () => {
  const tl = buildTimeline(HDFC_STAGES);
  const row = (lane: string) => {
    const r = tl.rows.find((x) => x.lane === lane);
    if (!r) throw new Error(lane);
    return r;
  };

  it("always draws the seven lanes in order, one row pitch apart", () => {
    expect(tl.rows.map((r) => r.lane)).toEqual([...LANES]);
    expect(tl.rows.map((r) => r.y)).toEqual(LANES.map((_, i) => GEO.top + i * GEO.pitch));
  });

  it("measures clock time, agent time and what running side by side saved", () => {
    expect(tl.totalMs).toBe(41_000);
    expect(tl.agentMs).toBe(47_800);
    expect(tl.savedMs).toBe(6_800);
    expect(tl.calls).toBe(11);
  });

  it("maps 0 to the label column and the total to the plot's right edge", () => {
    expect(row("research").bars[0].x).toBe(GEO.labelW);
    const last = row("explain").bars[1];
    expect(last.x + last.w).toBeCloseTo(GEO.labelW + GEO.plotW);
  });

  it("starts Bull and Bear at the same x and boxes only those two lanes", () => {
    expect(row("bull").bars[0].x).toBe(row("bear").bars[0].x);
    expect(tl.parallel).toEqual(["bull", "bear"]);
    expect(tl.box).not.toBeNull();
    expect(tl.box?.y).toBeLessThan(row("bull").y);
    expect((tl.box?.y ?? 0) + (tl.box?.h ?? 0)).toBeGreaterThan(row("bear").y + GEO.barH);
  });

  it("keeps cached and fresh segments apart and sums each lane", () => {
    expect(row("research").bars.map((b) => b.cached)).toEqual([true, false]);
    expect(row("research").ms).toBe(11_800);
    expect(row("checker").ms).toBe(6_400);
    expect(row("checker").cached).toBe(true);
    expect(row("judge").cached).toBe(false);
  });

  it("puts the duration label right of the bar, or left of it near the right edge", () => {
    expect(row("research").label).toEqual({
      x: row("research").bars[1].x + row("research").bars[1].w + 4,
      anchor: "start",
    });
    expect(row("explain").label?.anchor).toBe("end");
    expect(row("explain").label?.x).toBe(row("explain").bars[0].x - 4);
  });

  it("draws nothing side by side when stages follow each other, and a minimum bar width", () => {
    const solo = buildTimeline([
      { agent: "research", ticker: "X", started_ms: 0, ms: 1_000, calls: 1, cached: false },
      { agent: "judge", ticker: "X", started_ms: 1_000, ms: 1, calls: 1, cached: false },
    ]);
    expect(solo.box).toBeNull();
    expect(solo.parallel).toEqual([]);
    expect(solo.rows[5].bars[0].w).toBe(GEO.minBarW);
    expect(solo.rows[1].label).toBeNull();
  });

  it("still boxes an unexpected overlap: it means the scheduler changed", () => {
    const odd = buildTimeline([
      { agent: "skeptic", ticker: "X", started_ms: 0, ms: 1_000, calls: 1, cached: false },
      { agent: "judge", ticker: "X", started_ms: 500, ms: 1_000, calls: 1, cached: false },
    ]);
    expect(odd.parallel).toEqual(["skeptic", "judge"]);
  });

  it("ignores an overlap of 200 ms or less", () => {
    const touch = buildTimeline([
      { agent: "bull", ticker: "X", started_ms: 0, ms: 1_000, calls: 1, cached: false },
      { agent: "bear", ticker: "X", started_ms: 800, ms: 1_000, calls: 1, cached: false },
    ]);
    expect(touch.parallel).toEqual([]);
  });

  it("copes with no stages at all", () => {
    const empty = buildTimeline([]);
    expect(empty.totalMs).toBe(0);
    expect(empty.savedMs).toBe(0);
    expect(empty.rows.every((r) => r.bars.length === 0)).toBe(true);
  });

  it("maps agent names to lanes and filters stages by ticker", () => {
    expect(laneOf("verifier")).toBe("checker");
    expect(laneOf("explainer")).toBe("explain");
    expect(laneOf("scanner")).toBeNull();
    const all = [
      ...TCS_STAGES,
      ...HDFC_STAGES,
      { agent: "scanner", ticker: "TCS", started_ms: 0, ms: 1, calls: 0, cached: false },
    ];
    expect(tickersOf([...all, { agent: "judge", started_ms: 0, ms: 1, calls: 0, cached: false }])).toEqual([
      "TCS",
      "HDFCBANK",
    ]);
    expect(stagesFor(all, "TCS")).toHaveLength(TCS_STAGES.length);
  });
});
