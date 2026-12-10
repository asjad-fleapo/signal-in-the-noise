import { describe, expect, it } from "vitest";
import type { Limit } from "@/types";
import { BOOK, HOLDINGS, LIMITS, QUEUED } from "./__fixtures__/portfolio";
import {
  DEFAULT_STOP,
  LIMIT_MARK,
  addsUp,
  anyBreach,
  bookTotal,
  collapseHoldings,
  direction,
  limitSubject,
  meterFill,
  monthsBetween,
  nextFillDate,
  round,
  sharpeDaysDone,
  sortHoldings,
  stopActive,
  stopPct,
  sum,
  vsNifty,
} from "./bookModel";

const limit = (key: Limit["key"], state: Limit["state"]): Limit => ({ ...LIMITS[0], key, state });

describe("holdings", () => {
  it("sorts by share of the book, largest first, ties by name", () => {
    const sorted = sortHoldings([HOLDINGS[13], HOLDINGS[12], HOLDINGS[0]]);
    expect(sorted.map((h) => h.ticker)).toEqual(["RELIANCE", "ASIANPAINT", "MARUTI"]);
    expect(HOLDINGS[13].ticker).toBe("ASIANPAINT"); // the input is not mutated
  });

  it("keeps the top nine and folds the rest into one row with summed weight, chance range and weighted change", () => {
    const changes = { SBIN: 1, AXISBANK: -1, KOTAKBANK: 0.5 };
    const { rows, rest } = collapseHoldings(HOLDINGS, changes);
    expect(rows).toHaveLength(9);
    expect(rows[0].ticker).toBe("RELIANCE");
    expect(rest?.count).toBe(6);
    expect(rest?.weight).toBeCloseTo(21.4, 5); // SBI ties TCS at 5.0 and stays listed, so ITC is folded
    expect([rest?.minChance, rest?.maxChance]).toEqual([44, 56]);
    // (−1×4.5 + 0.5×3.7) / (4.5 + 3.7): only folded stocks with a known change count (SBI is listed).
    expect(rest?.dayChange).toBeCloseTo((-4.5 + 1.85) / 8.2, 5);
  });

  it("has no summary row for nine or fewer holdings, and no day change when none is known", () => {
    expect(collapseHoldings(HOLDINGS.slice(0, 9), {}).rest).toBeNull();
    expect(collapseHoldings(HOLDINGS, {}).rest?.dayChange).toBeNull();
  });

  it("checks that holdings plus cash make 100% within 0.1", () => {
    expect(bookTotal(HOLDINGS, 18)).toBeCloseTo(100, 5);
    expect(addsUp(HOLDINGS, 18)).toBe(true);
    expect(addsUp(HOLDINGS, 18.1)).toBe(true);
    expect(addsUp(HOLDINGS, 18.2)).toBe(false);
    expect(addsUp([], 100)).toBe(true);
  });
});

describe("meters", () => {
  it("draws 0–120% of the limit, so the limit mark sits at 83.3%", () => {
    expect(LIMIT_MARK).toBeCloseTo(83.33, 2);
    expect(meterFill(9.2, 10)).toBeCloseTo(76.67, 2);
    expect(meterFill(-6, -8)).toBeCloseTo(62.5, 2);
    expect(meterFill(10, 10)).toBeCloseTo(LIMIT_MARK, 5);
    expect(meterFill(20, 10)).toBe(100);
    expect(meterFill(0, 10)).toBe(0);
    expect(meterFill(5, 0)).toBe(0);
  });

  it("names the largest stock and sector; the drawdown meter has no subject", () => {
    expect(limitSubject(BOOK, "position")).toBe("Reliance");
    expect(limitSubject(BOOK, "sector")).toBe("Banking");
    expect(limitSubject(BOOK, "drawdown")).toBeNull();
    expect(limitSubject({ ...BOOK, holdings: [], sectors: [] }, "position")).toBeNull();
    expect(limitSubject({ ...BOOK, holdings: [], sectors: [] }, "sector")).toBeNull();
  });

  it("reads a breach only from the API's states", () => {
    expect(anyBreach(LIMITS)).toBe(false);
    expect(anyBreach([limit("sector", "breach")])).toBe(true);
    expect(anyBreach([limit("drawdown", "breach")])).toBe(false);
    expect(stopActive([limit("drawdown", "breach")])).toBe(true);
    expect(stopActive(LIMITS)).toBe(false);
  });

  it("takes the stop from the drawdown limit, −8 without one", () => {
    expect(stopPct(LIMITS)).toBe(-8);
    expect(stopPct([{ ...LIMITS[2], limit: -10 }])).toBe(-10);
    expect(stopPct([])).toBe(DEFAULT_STOP);
  });
});

describe("live card numbers", () => {
  it("counts trading days towards the 20 a Sharpe needs, clamped to 0–20", () => {
    expect(sharpeDaysDone(19)).toBe(1);
    expect(sharpeDaysDone(0)).toBe(20);
    expect(sharpeDaysDone(25)).toBe(0);
    expect(sharpeDaysDone(-3)).toBe(20);
  });

  it("gives the gap to NIFTY in points and a direction", () => {
    expect(vsNifty(0.12, 0.42)).toBe(-0.3);
    expect(vsNifty(1, 0.5)).toBe(0.5);
    expect(direction(0.1)).toBe("up");
    expect(direction(-0.1)).toBe("down");
    expect(direction(0)).toBe("flat");
  });
});

describe("helpers", () => {
  it("counts backtest months with both ends included", () => {
    expect(monthsBetween("2024-01-01", "2026-10-30")).toBe(34);
    expect(monthsBetween("2026-01-05", "2026-01-20")).toBe(1);
    expect(monthsBetween("2026-05-01", "2026-01-01")).toBe(0);
    expect(monthsBetween("bad", "2026-01-01")).toBe(0);
  });

  it("sums and rounds", () => {
    expect(sum([])).toBe(0);
    expect(sum([1, 2.5])).toBe(3.5);
    expect(round(1.005, 2)).toBe(1);
    expect(round(-6.95, 1)).toBe(-6.9);
  });
});

describe("nextFillDate", () => {
  it("is the earliest close any queued trade fills at, or null when none waits", () => {
    expect(nextFillDate(QUEUED)).toBe("2026-12-10");
    expect(nextFillDate(QUEUED.slice(0, 2))).toBe("2026-12-11");
    expect(nextFillDate([])).toBeNull();
  });
});
