import { describe, expect, it } from "vitest";
import { MARKET_STRIP, RUN } from "@/test/fixtures";
import { FEED, PORTFOLIO, feedItem, forecast, forty } from "./__fixtures__/home";
import {
  averageChance,
  caughtToday,
  collapse,
  direction,
  fakeHeading,
  fakeReason,
  fearKnobPct,
  fearLevel,
  isNotReady,
  isTodayIst,
  istClock,
  istWeekday,
  limitDetail,
  notReadyTickers,
  rankRows,
  staysFor,
  vixOf,
} from "./homeModel";

const PARTIAL = { ...RUN, id: 8, status: "partial" as const };

describe("rankRows", () => {
  it("ranks in server order from 1", () => {
    const rows = rankRows(forty(), RUN);
    expect(rows.map((r) => r.rank)).toEqual(Array.from({ length: 40 }, (_, i) => i + 1));
    expect(rows[0].forecast.ticker).toBe("HDFCBANK");
    expect(rows.every((r) => r.ready)).toBe(true);
  });

  it("keeps ties in the server's A-to-Z order", () => {
    const rows = rankRows([forecast("AXIS", 50), forecast("BAJAJ", 50)], RUN);
    expect(rows.map((r) => r.forecast.ticker)).toEqual(["AXIS", "BAJAJ"]);
  });

  it("moves stocks without a forecast from a partial run to the end", () => {
    const list = [forecast("OLD", 70, { run_id: 7 }), forecast("NEW", 40, { run_id: 8 })];
    const rows = rankRows(list, PARTIAL);
    expect(rows.map((r) => [r.rank, r.forecast.ticker, r.ready])).toEqual([
      [1, "NEW", true],
      [2, "OLD", false],
    ]);
    expect(notReadyTickers(rows)).toEqual(["OLD"]);
  });

  it("treats every row as ready without a run or after a done run", () => {
    expect(isNotReady(forecast("A", 50, { run_id: 1 }), null)).toBe(false);
    expect(isNotReady(forecast("A", 50, { run_id: 1 }), { ...RUN, id: 9 })).toBe(false);
  });
});

describe("collapse", () => {
  it("shows ranks 1-5, a middle of 32 and ranks 38-40 for 40 rows", () => {
    const view = collapse(rankRows(forty(), RUN));
    expect(view.top.map((r) => r.rank)).toEqual([1, 2, 3, 4, 5]);
    expect(view.middle).toEqual({ count: 32, from: 6, to: 37 });
    expect(view.bottom.map((r) => r.rank)).toEqual([38, 39, 40]);
  });

  it("shows every row and no middle with fewer than 9", () => {
    const rows = rankRows(forty().slice(0, 8), RUN);
    expect(collapse(rows)).toEqual({ top: rows, middle: null, bottom: [] });
  });

  it("has a middle of one with exactly 9 rows", () => {
    expect(collapse(rankRows(forty().slice(0, 9), RUN)).middle).toEqual({ count: 1, from: 6, to: 6 });
  });
});

describe("averageChance", () => {
  it("is the mean of the 40 to one decimal", () => {
    const list = forty();
    const mean = list.reduce((a, f) => a + f.p_yes, 0) / list.length;
    expect(averageChance(rankRows(list, RUN))).toBe(mean.toFixed(1));
  });

  it("rounds to one decimal", () => {
    expect(averageChance(rankRows([forecast("A", 52), forecast("B", 53), forecast("C", 52)], RUN))).toBe("52.3");
  });

  it("leaves out rows that are not ready, and is null with none ready", () => {
    const rows = rankRows([forecast("A", 60, { run_id: 8 }), forecast("B", 10, { run_id: 7 })], PARTIAL);
    expect(averageChance(rows)).toBe("60.0");
    expect(averageChance(rankRows([forecast("B", 10, { run_id: 7 })], PARTIAL))).toBeNull();
    expect(averageChance([])).toBeNull();
  });
});

describe("price direction", () => {
  it.each([
    [0.3, "up"],
    [-0.2, "down"],
    [0, "flat"],
  ] as const)("%s is %s", (n, dir) => {
    expect(direction(n)).toBe(dir);
  });
});

describe("fear meter", () => {
  it("reads India VIX from the strip", () => {
    expect(vixOf(MARKET_STRIP)).toBe(12.4);
    expect(vixOf({ ...MARKET_STRIP, indices: [] })).toBeNull();
  });

  it.each([
    [12.84, 14.2],
    [20, 50],
    [5, 8],
    [40, 92],
  ])("places the knob for VIX %s at %s%%", (vix, pos) => {
    expect(fearKnobPct(vix)).toBeCloseTo(pos, 5);
  });

  it.each([
    [12.84, "low"],
    [15, "medium"],
    [22, "medium"],
    [22.1, "high"],
  ] as const)("calls VIX %s %s", (vix, level) => {
    expect(fearLevel(vix)).toBe(level);
  });
});

describe("fakes card", () => {
  it("uses the file name for a trick PDF and the quoted headline otherwise", () => {
    expect(fakeHeading(FEED.items[1])).toBe("TCS_analyst_note.pdf");
    expect(fakeHeading(FEED.items[0])).toBe("“Reliance chairman arrested in ₹12,000 cr fraud”");
  });

  it("uses trust_reason, else the first two failed checks", () => {
    expect(fakeReason(FEED.items[0])).toBe("WhatsApp forward. 140 copies in 9 minutes. Not used.");
    expect(fakeReason(FEED.items[1])).toBe("Hidden text tried to give our AI orders. File not used.");
  });

  it("shows the unchanged number of the first ticker", () => {
    expect(staysFor(feedItem("a"), forty())).toEqual({ ticker: "HDFCBANK", p: 62 });
    expect(staysFor(feedItem("a", { tickers: [] }), forty())).toBeNull();
  });

  it("hides the number when a revision was committed after the item", () => {
    const item = feedItem("a", { received_at: "2026-12-09T10:00:00Z" });
    const revised = [forecast("HDFCBANK", 54, { version: 2, committed_at: "2026-12-09T11:00:00Z" })];
    expect(staysFor(item, revised)).toBeNull();
    const before = [forecast("HDFCBANK", 54, { version: 2, committed_at: "2026-12-09T09:00:00Z" })];
    expect(staysFor(item, before)).toEqual({ ticker: "HDFCBANK", p: 54 });
  });

  it("lists only rejected and trick items received today (IST)", () => {
    const now = new Date("2026-12-09T20:00:00Z"); // 01:30 IST on 10 Dec
    const items = [
      feedItem("today", { received_at: "2026-12-09T19:00:00Z" }), // 00:30 IST 10 Dec
      feedItem("yesterday", { received_at: "2026-12-09T18:00:00Z" }), // 23:30 IST 9 Dec
      feedItem("real", { received_at: "2026-12-09T19:30:00Z", trust: "verified" }),
    ];
    expect(caughtToday(items, now).map((i) => i.id)).toEqual(["today"]);
    expect(isTodayIst("2026-12-09T19:00:00Z", now)).toBe(true);
    expect(caughtToday(items).length).toBeLessThanOrEqual(1);
  });
});

describe("limit details", () => {
  it("names the biggest holding and the biggest sector, and nothing for drawdown", () => {
    expect(limitDetail(PORTFOLIO, "position")).toBe("Reliance");
    expect(limitDetail(PORTFOLIO, "sector")).toBe("Banking");
    expect(limitDetail(PORTFOLIO, "drawdown")).toBeUndefined();
    expect(limitDetail({ ...PORTFOLIO, holdings: [] }, "position")).toBeUndefined();
  });
});

describe("IST helpers", () => {
  it("formats the IST clock and weekday whatever the browser zone", () => {
    expect(istClock("2026-12-09T10:00:00Z")).toBe("15:30 IST");
    expect(istWeekday("2026-12-09T10:00:00Z", "en")).toBe("Wed");
    expect(istWeekday("2026-12-09T20:00:00Z", "hi")).toBe("गुरु");
  });
});
