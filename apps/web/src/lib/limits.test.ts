import { describe, expect, it } from "vitest";
import { PORTFOLIO } from "@/test/fixtures";
import type { Portfolio } from "@/types";
import { heldWeight, previewTrade } from "./limits";

const book = (over: Partial<Portfolio> = {}): Portfolio => ({
  ...PORTFOLIO,
  cash_pct: 40,
  holdings: [],
  sectors: [{ name: "Banking", weight_pct: 21 }],
  limits: [],
  trades: [],
  ...over,
});

const holding = (ticker: string, weight_pct: number) => ({
  ticker,
  name: ticker,
  sector: "Banking",
  weight_pct,
  value: 0,
  qty: 0,
  avg_price: 0,
  last_price: 0,
  pnl_pct: 0,
  p_yes: 55,
});

describe("previewTrade", () => {
  it("fits when the stock and its sector stay inside their limits", () => {
    const p = previewTrade(book(), "HDFCBANK", "Banking", 6);
    expect(p).toMatchObject({ positionAfter: 6, sectorAfter: 27, positionOk: true, sectorOk: true, fits: true });
    expect(p.sectorChanges).toBe(true);
    expect(p.maxAllowedPct).toBe(9);
  });

  it("keeps the sector total when the stock is already held at that size", () => {
    const p = previewTrade(
      book({ holdings: [holding("HDFCBANK", 6)], sectors: [{ name: "Banking", weight_pct: 27 }] }),
      "HDFCBANK",
      "Banking",
      6,
    );
    expect(p.sectorAfter).toBe(27);
    expect(p.sectorChanges).toBe(false);
    expect(p.fits).toBe(true);
  });

  it("refuses a sector breach and says the most that fits", () => {
    const p = previewTrade(book({ sectors: [{ name: "Banking", weight_pct: 27 }] }), "HDFCBANK", "Banking", 6);
    expect(p.sectorAfter).toBe(33);
    expect(p.sectorOk).toBe(false);
    expect(p.fits).toBe(false);
    expect(p.maxAllowedPct).toBe(3);
  });

  it("refuses more than 10% in one stock", () => {
    const p = previewTrade(book({ sectors: [] }), "TCS", "IT", 12);
    expect(p.positionOk).toBe(false);
    expect(p.fits).toBe(false);
    expect(p.maxAllowedPct).toBe(10);
  });

  it("keeps the 10% cash floor", () => {
    const p = previewTrade(book({ cash_pct: 13, sectors: [] }), "TCS", "IT", 5);
    expect(p.positionOk && p.sectorOk).toBe(true);
    expect(p.fits).toBe(false);
    expect(p.maxAllowedPct).toBe(3);
  });

  it("never allows less than what is held", () => {
    const p = previewTrade(
      book({ holdings: [holding("HDFCBANK", 4)], sectors: [{ name: "Banking", weight_pct: 34 }] }),
      "HDFCBANK",
      "Banking",
      5,
    );
    expect(p.maxAllowedPct).toBe(4);
  });

  it("pauses every add while the drawdown stop is on", () => {
    const limits: Portfolio["limits"] = [
      { key: "drawdown", label: "", current: -9, limit: -8, detail: "", state: "breach" },
    ];
    const p = previewTrade(book({ limits }), "HDFCBANK", "Banking", 2);
    expect(p.paused).toBe(true);
    expect(p.fits).toBe(false);
    expect(p.maxAllowedPct).toBe(0);
  });
});

describe("heldWeight", () => {
  const trade = (at: string, to_pct: number, ticker = "HDFCBANK") => ({
    at,
    ticker,
    side: "add" as const,
    from_pct: 0,
    to_pct,
    price: 1,
    reason: "",
  });

  it("is 0 for a stock the book does not hold", () => {
    expect(heldWeight(book(), "HDFCBANK")).toBe(0);
  });

  it("reads the holding when no trade names it", () => {
    expect(heldWeight(book({ holdings: [holding("HDFCBANK", 3.76)] }), "HDFCBANK")).toBe(3.76);
  });

  it("prefers the newest trade's target, queued or filled", () => {
    const trades = [
      trade("2026-12-09T09:00:00+05:30", 3.8),
      trade("2026-12-10T09:00:00+05:30", 5),
      trade("2026-12-11T09:00:00+05:30", 9, "TCS"),
    ];
    expect(heldWeight(book({ holdings: [holding("HDFCBANK", 3.76)], trades }), "HDFCBANK")).toBe(5);
    expect(heldWeight(book({ trades: [...trades].reverse() }), "HDFCBANK")).toBe(5);
  });
});
