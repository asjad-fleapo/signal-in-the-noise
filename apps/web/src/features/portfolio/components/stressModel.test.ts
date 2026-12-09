import { describe, expect, it } from "vitest";
import { BOOK, CUSTOM, NIFTY_10, STRESS } from "./__fixtures__/portfolio";
import { sum } from "./bookModel";
import {
  ZERO_INPUTS,
  allZero,
  cardState,
  clampInput,
  customLabel,
  customRequest,
  fallScale,
  fallWidth,
  isPreset,
  overshoot,
  planView,
  rupeesAbout,
  selectedKey,
  weightsAfter,
  worstTable,
} from "./stressModel";

describe("cards", () => {
  it("names the state from breaches_stop and the sign of the move", () => {
    expect(cardState(NIFTY_10)).toBe("breach");
    expect(cardState({ portfolio_pct: -3.1, breaches_stop: false })).toBe("inside");
    expect(cardState({ portfolio_pct: 0.6, breaches_stop: false })).toBe("gain");
    expect(cardState({ portfolio_pct: 0.04, breaches_stop: false })).toBe("flat");
  });

  it("selects the ?key= card, else the first one past the stop, else the first", () => {
    expect(selectedKey(STRESS.results, "it_15")).toBe("it_15");
    expect(selectedKey(STRESS.results, "nope")).toBe("nifty_10");
    expect(selectedKey(STRESS.results, null)).toBe("nifty_10");
    expect(selectedKey([STRESS.results[0], STRESS.results[2]], null)).toBe("repo_50");
    expect(selectedKey([], "x")).toBeNull();
  });

  it("knows the four presets", () => {
    expect(isPreset("inr_5")).toBe(true);
    expect(isPreset("custom")).toBe(false);
  });
});

describe("fall bar", () => {
  it("sizes the rupee move to the nearest hundred and the overshoot past the stop", () => {
    expect(rupeesAbout(1_001_240, -8.4)).toBe(84_100);
    expect(overshoot(-8.4, 0)).toBe(0.4);
    expect(overshoot(-3, -2)).toBe(0);
    expect(overshoot(-7, -2, -8)).toBe(1);
  });

  it("scales to 10% unless the fall is bigger, and draws no fill for a gain", () => {
    expect(fallScale(-8.4, -6.9, -8)).toBe(10);
    expect(fallScale(-12.3)).toBe(13);
    expect(fallWidth(-8.4, 10)).toBeCloseTo(84, 5);
    expect(fallWidth(-8, 10)).toBe(80);
    expect(fallWidth(-20, 10)).toBe(100);
    expect(fallWidth(0.6, 10)).toBe(0);
  });
});

describe("worstTable", () => {
  it("adds the hardest-hit rows, the other stocks and cash up to the whole-book number", () => {
    const table = worstTable(NIFTY_10, BOOK);
    expect(table.rows.map((r) => [r.name, r.weight])).toEqual([
      ["SBI", 5],
      ["Axis Bank", 4.5],
      ["L&T", 7.4],
    ]);
    expect(table.rows[0].cost).toBeCloseTo(-0.65, 5);
    expect(table.other.count).toBe(12);
    expect(sum(table.rows.map((r) => r.cost)) + table.other.cost + 0).toBeCloseTo(table.total, 10);
    expect(table.other.avgPct).toBeCloseTo((table.other.cost / table.other.weight) * 100, 10);
    expect(table.cashPct).toBe(18);
  });

  it("falls back to the ticker for an unknown stock and has no average without other stocks", () => {
    const table = worstTable({ ...NIFTY_10, worst: [{ ticker: "ZZZ", pct: -5 }] }, { holdings: [], cash_pct: 100 });
    expect(table.rows[0]).toMatchObject({ name: "ZZZ", weight: 0 });
    expect(table.rows[0].cost).toBeCloseTo(0, 10);
    expect(table.other).toMatchObject({ count: 0, avgPct: null });
  });
});

describe("planView", () => {
  const plan = NIFTY_10.plan ?? [];

  it("keeps trims of 0.1 or more in the API's order and raises cash by every trim", () => {
    const view = planView(plan, BOOK);
    expect(view.rows.map((r) => r.name)).toEqual(["SBI", "Axis Bank", "L&T", "ICICI Bank", "Reliance"]);
    expect(view.cashFrom).toBe(18);
    expect(view.cashTo).toBeCloseTo(30.05, 5);
  });

  it("leaves the weights after the plan plus cash at 100%", () => {
    const after = weightsAfter(BOOK.holdings, plan);
    const view = planView(plan, BOOK);
    expect(sum(Object.values(after)) + view.cashTo).toBeCloseTo(100, 5);
    expect(after.SBIN).toBe(3);
    expect(after.TCS).toBe(5);
  });

  it("follows the biggest sector from before the plan to after it", () => {
    const sector = planView(plan, BOOK).sector;
    expect(sector?.name).toBe("Banking");
    expect(sector?.from).toBeCloseTo(26.7, 5);
    expect(sector?.to).toBeCloseTo(19.9, 5);
    expect(planView(plan, { holdings: [], cash_pct: 100 }).sector).toBeNull();
  });

  it("uses the ticker when the holding is unknown", () => {
    expect(planView([{ ticker: "ZZZ", from_pct: 2, to_pct: 1 }], BOOK).rows[0].name).toBe("ZZZ");
  });
});

describe("custom what-if", () => {
  it("bounds every slider to its range and step", () => {
    expect(clampInput("nifty", -50)).toBe(-20);
    expect(clampInput("nifty", 15)).toBe(10);
    expect(clampInput("repo", 30)).toBe(25);
    expect(clampInput("repo", 1000)).toBe(100);
    expect(clampInput("sectorMove", Number.NaN)).toBe(0);
  });

  it("is all zero only when every move is zero", () => {
    expect(allZero(ZERO_INPUTS)).toBe(true);
    expect(allZero({ ...ZERO_INPUTS, sectorMove: -1 })).toBe(false);
  });

  it("sends only non-zero shocks, with a weaker rupee as a positive usdinr_pct", () => {
    expect(customRequest({ nifty: -5, repo: 25, rupee: -2, sector: "IT", sectorMove: -10 })).toEqual({
      label: "NIFTY −5%, repo +25 bps, rupee −2%, IT −10%",
      shocks: { nifty_pct: -5, repo_bps: 25, usdinr_pct: 2, sector: { IT: -10 } },
    });
    expect(customRequest({ ...ZERO_INPUTS, repo: -50 })).toEqual({ label: "repo −50 bps", shocks: { repo_bps: -50 } });
  });

  it("never sends an unknown sector", () => {
    expect(customRequest({ ...ZERO_INPUTS, sector: "Crypto", sectorMove: 5 }).shocks).toEqual({});
  });

  it("labels the custom card from its inputs", () => {
    expect(customLabel({ ...ZERO_INPUTS, rupee: 3 })).toBe("rupee +3%");
    expect(customLabel(ZERO_INPUTS)).toBe("");
    expect(CUSTOM.key).toBe("custom");
  });
});
