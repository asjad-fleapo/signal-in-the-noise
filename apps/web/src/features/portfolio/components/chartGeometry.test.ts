import { describe, expect, it } from "vitest";
import { BACKTEST } from "./__fixtures__/portfolio";
import { CHART, chartGeometry, lowestPoint, stopHits } from "./chartGeometry";

describe("lowestPoint", () => {
  it("finds the deepest dip, the first one on a tie", () => {
    expect(lowestPoint(BACKTEST.drawdown)).toEqual({ index: 2, point: { date: "2025-03-04", pct: -7.2 } });
    const tie = [
      { date: "a", pct: -2 },
      { date: "b", pct: -2 },
    ];
    expect(lowestPoint(tie)?.point.date).toBe("a");
    expect(lowestPoint([])).toBeNull();
  });

  it("matches the backtest's own biggest dip", () => {
    expect(lowestPoint(BACKTEST.drawdown)?.point.pct).toBe(BACKTEST.max_drawdown_pct);
  });
});

describe("stopHits", () => {
  it("counts each crossing of the stop once", () => {
    const pts = [0, -8.2, -9, -7, -8, -3].map((pct, i) => ({ date: String(i), pct }));
    expect(stopHits(pts, -8)).toBe(2);
    expect(stopHits(BACKTEST.drawdown, -8)).toBe(0);
  });
});

describe("chartGeometry", () => {
  it("puts 0 at the top, the stop line below the low when the rules stayed inside, and labels the low", () => {
    const geo = chartGeometry(BACKTEST.drawdown, -8);
    expect(geo).not.toBeNull();
    if (!geo) return;
    expect(geo.zeroY).toBe(CHART.top);
    expect(geo.floor).toBeCloseTo(-8.9, 5);
    expect(geo.stopY).toBeGreaterThan(geo.low.y);
    expect(geo.stopY).toBeLessThan(CHART.bottom);
    expect(geo.low).toMatchObject({ x: 237, pct: -7.2, date: "2025-03-04" });
    expect(geo.line.startsWith(`M${String(CHART.left)},${String(CHART.top)}`)).toBe(true);
    expect(geo.area.endsWith("Z")).toBe(true);
  });

  it("widens the axis when the low is past the stop", () => {
    const geo = chartGeometry(
      [
        { date: "a", pct: 0 },
        { date: "b", pct: -10 },
      ],
      -8,
    );
    expect(geo?.floor).toBeCloseTo(-10.9, 5);
    expect(geo?.low.y).toBeGreaterThan(geo?.stopY ?? Infinity);
  });

  it("draws a single point at the left edge and nothing for no points", () => {
    expect(chartGeometry([{ date: "a", pct: -1 }], -8)?.low.x).toBe(CHART.left);
    expect(chartGeometry([], -8)).toBeNull();
  });
});
