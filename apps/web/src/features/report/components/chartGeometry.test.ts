import { describe, expect, it } from "vitest";
import { CALIBRATION } from "./__fixtures__/report";
import {
  CHART,
  MIN_BUCKET_N,
  axisRange,
  bucketFor,
  bucketLabel,
  calloutFor,
  points,
  radiusOf,
  splitBuckets,
  ticks,
  xOf,
  yOf,
  type Bucket,
} from "./chartGeometry";

const B = CALIBRATION.buckets;
const DESIGN_AXIS = { lo: 40, hi: 75 };
const bucket = (over: Partial<Bucket>): Bucket => ({
  lo: 50,
  hi: 55,
  said_mid: 52.5,
  happened_pct: 51,
  n: 100,
  ...over,
});

describe("chart geometry (spec 07, Logic 7)", () => {
  it("maps the design's buckets to the frame's x, y and r", () => {
    expect(xOf(42.5, DESIGN_AXIS)).toBe(57.9);
    expect(yOf(44, DESIGN_AXIS)).toBe(153.7);
    expect(xOf(62.5, DESIGN_AXIS)).toBe(200.7);
    expect(yOf(58, DESIGN_AXIS)).toBe(89.7);
    expect(radiusOf(168)).toBe(5.9);
    expect(radiusOf(356)).toBe(8.6);
  });

  it("puts the axis ends on the plot box corners", () => {
    expect(xOf(40, DESIGN_AXIS)).toBe(CHART.left);
    expect(xOf(75, DESIGN_AXIS)).toBe(CHART.right);
    expect(yOf(40, DESIGN_AXIS)).toBe(CHART.bottom);
    expect(yOf(75, DESIGN_AXIS)).toBe(CHART.top);
  });

  it("never draws a dot smaller than 4", () => {
    expect(radiusOf(1)).toBe(4);
    expect(radiusOf(0)).toBe(4);
  });

  it("keeps the 40–75 axes for in-range data and widens both in steps of 5 otherwise", () => {
    expect(axisRange(B)).toEqual(DESIGN_AXIS);
    expect(axisRange([])).toEqual(DESIGN_AXIS);
    expect(axisRange([bucket({ happened_pct: 35 }), bucket({ said_mid: 77.5, happened_pct: 81 })])).toEqual({
      lo: 35,
      hi: 85,
    });
  });

  it("puts ticks at the multiples of 10 inside the axis", () => {
    expect(ticks(DESIGN_AXIS)).toEqual([40, 50, 60, 70]);
    expect(ticks({ lo: 35, hi: 75 })).toEqual([40, 50, 60, 70]);
  });

  it("hides buckets under n = 20 from the chart and keeps them for the footnote", () => {
    const { shown, hidden } = splitBuckets(B);
    expect(shown).toHaveLength(6);
    expect(hidden).toEqual([B[6]]);
    expect(shown.every((b) => b.n >= MIN_BUCKET_N)).toBe(true);
    expect(splitBuckets([bucket({ n: 20 })]).shown).toHaveLength(1);
  });

  it("places one point per bucket from the API values", () => {
    const pts = points(B.slice(0, 2), DESIGN_AXIS);
    expect(pts.map((p) => [p.x, p.y, p.r])).toEqual([
      [57.9, 153.7, 5.9],
      [93.6, 144.6, 7.9],
    ]);
  });

  it("finds the bucket holding a chance, including the open-ended top bucket", () => {
    expect(bucketFor(62, B)?.lo).toBe(60);
    expect(bucketFor(60, B)?.lo).toBe(60);
    expect(bucketFor(65, B)?.lo).toBe(65);
    expect(bucketFor(91, B)?.lo).toBe(70);
    expect(bucketFor(12, B)).toBeNull();
  });

  it("labels buckets as ranges, with + for the open top", () => {
    expect(bucketLabel(B[4])).toBe("60–65");
    expect(bucketLabel(B[6])).toBe("70+");
  });

  it("puts the callout top-left for a dot on the right, with a leader line ending at the dot's edge", () => {
    const pts = points(B, DESIGN_AXIS);
    const dot = pts[4];
    const c = calloutFor(dot, pts);
    expect(c.x).toBe(CHART.left + 8);
    expect(c.y).toBe(CHART.top + 8);
    expect(c.lineFrom.y).toBe(c.y + c.h);
    expect(Math.hypot(c.lineTo.x - dot.x, c.lineTo.y - dot.y)).toBeCloseTo(dot.r, 0);
  });

  it("moves the callout to a free corner when a dot sits under the first choice", () => {
    const axis = { lo: 35, hi: 75 };
    const pts = points(
      [bucket({ said_mid: 48, happened_pct: 69 }), bucket({ lo: 60, said_mid: 62, happened_pct: 50 })],
      axis,
    );
    const c = calloutFor(pts[1], pts);
    expect(c.x).toBe(CHART.right - 8 - c.w);
  });

  it("uses the right side first for a dot on the left, then the lower right, else the first choice", () => {
    const left = points([bucket({ said_mid: 42, happened_pct: 44 })], DESIGN_AXIS)[0];
    expect(calloutFor(left).x).toBe(CHART.right - 8 - 118);
    const blockers = points(
      [
        bucket({ said_mid: 42, happened_pct: 44 }),
        bucket({ said_mid: 70, happened_pct: 72 }),
        bucket({ said_mid: 47, happened_pct: 72 }),
      ],
      DESIGN_AXIS,
    );
    const low = calloutFor(blockers[0], blockers);
    expect(low.y).toBeGreaterThan(CHART.top + 8);
    const everywhere = [...blockers, ...points([bucket({ said_mid: 70, happened_pct: 55 })], DESIGN_AXIS)];
    expect(calloutFor(everywhere[0], everywhere).y).toBe(CHART.top + 8);
  });

  it("starts the leader line on the box's top edge when the dot is above the box", () => {
    const p = { bucket: bucket({}), x: 200, y: 30, r: 5 };
    const c = calloutFor(p, [p]);
    expect(c.lineFrom.y).toBe(c.y);
  });
});
