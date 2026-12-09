/**
 * Pure geometry for the backtest calibration chart (spec 07, Logic 7). The chart is hand-drawn SVG:
 * this module turns the API's buckets into points, radii, ticks and the callout box, so it can be tested alone.
 */
import type { Calibration } from "@/types";

export type Bucket = Calibration["buckets"][number];

/** SVG canvas and plot box (spec 07 §3: 304×210, plot x 40–290, y 12–172). */
export const CHART = { width: 304, height: 210, left: 40, right: 290, top: 12, bottom: 172 } as const;

/** Buckets with fewer forecasts than this are not drawn; the footnote lists them instead. */
export const MIN_BUCKET_N = 20;

/** The design's axes run 40–75; real data outside that widens both axes in steps of 5 so the diagonal stays at 45°. */
const DEFAULT_LO = 40;
const DEFAULT_HI = 75;
const AXIS_STEP = 5;
const TICK_STEP = 10;
const MIN_RADIUS = 4;
const RADIUS_DIVISOR = 2.2;
const CALLOUT_W = 118;
const CALLOUT_H = 34;
const CALLOUT_INSET = 8;

export interface Axis {
  lo: number;
  hi: number;
}

export interface Point {
  bucket: Bucket;
  x: number;
  y: number;
  r: number;
}

export interface Callout {
  x: number;
  y: number;
  w: number;
  h: number;
  /** End of the leader line, at the dot's edge side. */
  lineFrom: { x: number; y: number };
  lineTo: { x: number; y: number };
}

/** Round to one decimal, so SVG attributes stay short and tests compare exactly. */
function r1(v: number): number {
  return Math.round(v * 10) / 10;
}

/** Split buckets into those drawn (n ≥ 20) and those only listed in the footnote. */
export function splitBuckets(buckets: Bucket[]): { shown: Bucket[]; hidden: Bucket[] } {
  return {
    shown: buckets.filter((b) => b.n >= MIN_BUCKET_N),
    hidden: buckets.filter((b) => b.n < MIN_BUCKET_N),
  };
}

/** One shared range for both axes: 40–75 unless a drawn value falls outside it. */
export function axisRange(buckets: Bucket[]): Axis {
  const values = buckets.flatMap((b) => [b.said_mid, b.happened_pct]);
  const lo = Math.min(DEFAULT_LO, ...values.map((v) => Math.floor(v / AXIS_STEP) * AXIS_STEP));
  const hi = Math.max(DEFAULT_HI, ...values.map((v) => Math.ceil(v / AXIS_STEP) * AXIS_STEP));
  return { lo, hi };
}

/** x pixel for a "we said" value. */
export function xOf(v: number, axis: Axis): number {
  return r1(CHART.left + ((v - axis.lo) / (axis.hi - axis.lo)) * (CHART.right - CHART.left));
}

/** y pixel for an "it happened" value. */
export function yOf(v: number, axis: Axis): number {
  return r1(CHART.bottom - ((v - axis.lo) / (axis.hi - axis.lo)) * (CHART.bottom - CHART.top));
}

/** Dot radius: bigger dot = more forecasts, never smaller than 4. */
export function radiusOf(n: number): number {
  return r1(Math.max(MIN_RADIUS, Math.sqrt(n) / RADIUS_DIVISOR));
}

/** Grid lines and tick labels at every multiple of 10 inside the axis (40, 50, 60, 70 for the design's 40–75). */
export function ticks(axis: Axis): number[] {
  const out: number[] = [];
  for (let v = Math.ceil(axis.lo / TICK_STEP) * TICK_STEP; v < axis.hi; v += TICK_STEP) out.push(v);
  return out;
}

/** The drawn dots in bucket order. */
export function points(buckets: Bucket[], axis: Axis): Point[] {
  return buckets.map((bucket) => ({
    bucket,
    x: xOf(bucket.said_mid, axis),
    y: yOf(bucket.happened_pct, axis),
    r: radiusOf(bucket.n),
  }));
}

/** The bucket a chance falls in: lo ≤ p < hi, and the open-ended top bucket takes everything above its lo. */
export function bucketFor(p: number, buckets: Bucket[]): Bucket | null {
  return buckets.find((b) => p >= b.lo && (b.hi === null || p < b.hi)) ?? null;
}

/** "60–65", or "70+" for the open-ended top bucket. */
export function bucketLabel(b: Bucket): string {
  return b.hi === null ? `${String(b.lo)}+` : `${String(b.lo)}–${String(b.hi)}`;
}

/** True when a dot (with a small margin) touches the box at (x, y). */
function overlaps(x: number, y: number, p: Point): boolean {
  const m = p.r + 2;
  return p.x + m > x && p.x - m < x + CALLOUT_W && p.y + m > y && p.y - m < y + CALLOUT_H;
}

/**
 * Callout box for the highlighted dot: the first of top-left, top-right or lower-right inside the plot that
 * covers no dot (top-left first when the dot sits on the right, as in the frame), with a leader line to the dot.
 */
export function calloutFor(p: Point, all: Point[] = [p]): Callout {
  const leftX = CHART.left + CALLOUT_INSET;
  const rightX = CHART.right - CALLOUT_INSET - CALLOUT_W;
  const topY = CHART.top + CALLOUT_INSET;
  const lowY = CHART.bottom - CALLOUT_H - 4 * CALLOUT_INSET; // clear of the two notes in the lower right
  const onRight = p.x >= (CHART.left + CHART.right) / 2;
  const spots = onRight
    ? [
        { x: leftX, y: topY },
        { x: rightX, y: topY },
      ]
    : [
        { x: rightX, y: topY },
        { x: leftX, y: topY },
        { x: rightX, y: lowY },
      ];
  const spot = spots.find((s) => !all.some((q) => overlaps(s.x, s.y, q))) ?? spots[0];
  const lineFrom = {
    x: Math.min(Math.max(p.x, spot.x + CALLOUT_INSET), spot.x + CALLOUT_W - CALLOUT_INSET),
    y: p.y > spot.y + CALLOUT_H ? spot.y + CALLOUT_H : spot.y,
  };
  const dx = lineFrom.x - p.x;
  const dy = lineFrom.y - p.y;
  const len = Math.hypot(dx, dy) || 1;
  const lineTo = { x: r1(p.x + (dx / len) * p.r), y: r1(p.y + (dy / len) * p.r) };
  return { x: spot.x, y: spot.y, w: CALLOUT_W, h: CALLOUT_H, lineFrom, lineTo };
}
