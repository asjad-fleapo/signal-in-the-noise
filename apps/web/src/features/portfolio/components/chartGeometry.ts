/**
 * Pure geometry for the BACKTEST drawdown chart (spec 15, Logic 7): plain SVG, no chart library.
 * x follows the order of the points (one per trading day), y runs from 0 at the top to just below the stop.
 */

export interface DrawdownPoint {
  date: string;
  pct: number;
}

/** SVG canvas and plot box. */
export const CHART = { width: 450, height: 196, left: 34, right: 440, top: 10, bottom: 176 } as const;

/** Room below the lower of the stop and the low, so both lines sit inside the plot. */
const FLOOR_MARGIN = 0.9;

export interface ChartGeometry {
  /** SVG path of the drawdown line. */
  line: string;
  /** Closed path under the line, for the light fill. */
  area: string;
  /** Lowest point of the series (the labelled low). */
  low: { x: number; y: number; pct: number; date: string };
  stopY: number;
  zeroY: number;
  /** The bottom of the y axis, in %. */
  floor: number;
}

function r1(v: number): number {
  return Math.round(v * 10) / 10;
}

/** The deepest point of the series (first one on ties); null for an empty series. */
export function lowestPoint(points: readonly DrawdownPoint[]): { index: number; point: DrawdownPoint } | null {
  if (points.length === 0) return null;
  let index = 0;
  points.forEach((p, i) => {
    if (p.pct < points[index].pct) index = i;
  });
  return { index, point: points[index] };
}

/** How many times the series went from above the stop to at or below it. */
export function stopHits(points: readonly DrawdownPoint[], stop: number): number {
  let hits = 0;
  let below = false;
  for (const p of points) {
    const now = p.pct <= stop;
    if (now && !below) hits += 1;
    below = now;
  }
  return hits;
}

/** Points, line, area, the low and the stop line in SVG coordinates; null when there are no points. */
export function chartGeometry(points: readonly DrawdownPoint[], stop: number): ChartGeometry | null {
  const lowest = lowestPoint(points);
  if (!lowest) return null;
  const floor = Math.min(stop, lowest.point.pct) - FLOOR_MARGIN;
  const span = CHART.right - CHART.left;
  const step = points.length > 1 ? span / (points.length - 1) : 0;
  const x = (i: number) => r1(CHART.left + i * step);
  const y = (pct: number) => r1(CHART.top + (Math.min(0, pct) / floor) * (CHART.bottom - CHART.top));
  const coords = points.map((p, i) => `${String(x(i))},${String(y(p.pct))}`);
  const zeroY = y(0);
  const line = `M${coords.join(" L")}`;
  const area = `${line} L${String(x(points.length - 1))},${String(zeroY)} L${String(x(0))},${String(zeroY)} Z`;
  return {
    line,
    area,
    low: { x: x(lowest.index), y: y(lowest.point.pct), pct: lowest.point.pct, date: lowest.point.date },
    stopY: y(stop),
    zeroY,
    floor,
  };
}
