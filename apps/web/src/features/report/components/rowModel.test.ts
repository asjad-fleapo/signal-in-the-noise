import { describe, expect, it } from "vitest";
import { HDFC, INFY, TCS, row, version } from "./__fixtures__/report";
import { istClock, istDay, pageCount, parsePage, toRowView } from "./rowModel";

describe("ledger row view-model (spec 07, Logic 2–3)", () => {
  it("shows one value and the date for an unrevised row", () => {
    const v = toRowView(INFY, "en");
    expect(v.prev).toBeNull();
    expect(v.earlier).toEqual([]);
    expect(v.delta).toBe(0);
    expect(v.newSources).toBe(0);
    expect(v.committedTime).toBe("15:30");
    expect(v.committedSub).toEqual({ kind: "date", date: "9 Dec" });
    expect(v.firstChance).toBe(55);
  });

  it("keeps the struck previous version next to the current one when revised", () => {
    const v = toRowView(HDFC, "en");
    expect(v.current.p_yes).toBe(54);
    expect(v.prev?.p_yes).toBe(62);
    expect(v.delta).toBe(-8);
    expect(v.newSources).toBe(1);
    expect(v.committedTime).toBe("15:42");
    expect(v.committedSub).toEqual({ kind: "v1At", time: "15:30" });
    expect(v.firstChance).toBe(62);
    expect(toRowView(TCS, "en").delta).toBe(2);
  });

  it("with three versions strikes only the previous one and lists every earlier version", () => {
    const three = row({
      versions: [
        version({ p_yes: 60, superseded: true }),
        version({ version: 2, p_yes: 57, superseded: true }),
        version({ version: 3, p_yes: 52, reason: "Q3 results" }),
      ],
    });
    const v = toRowView(three, "en");
    expect(v.prev?.version).toBe(2);
    expect(v.earlier.map((e) => e.version)).toEqual([1, 2]);
    expect(v.delta).toBe(-5);
    expect(v.firstChance).toBe(60);
  });

  it("falls back to the newest version and the ticker when the API leaves gaps", () => {
    const v = toRowView(row({ name: "", versions: [version({ superseded: true })] }), "en");
    expect(v.current.version).toBe(1);
    expect(v.name).toBe("INFY");
  });

  it("never counts fewer receipts as new", () => {
    const fewer = row({
      versions: [version({ superseded: true, source_count: 6 }), version({ version: 2, source_count: 4 })],
    });
    expect(toRowView(fewer, "en").newSources).toBe(0);
  });

  it("prints times in IST whatever the browser zone", () => {
    expect(istClock("2026-12-09T10:12:00Z")).toBe("15:42");
    expect(istDay("2026-12-09T10:12:00Z", "en")).toBe("9 Dec");
    expect(istDay("2026-12-09T10:12:00Z", "hi")).toBe("9 दिसं");
  });

  it("counts pages and reads ?page= safely", () => {
    expect(pageCount(40, 8)).toBe(5);
    expect(pageCount(41, 8)).toBe(6);
    expect(pageCount(0, 8)).toBe(1);
    expect(parsePage("2")).toBe(2);
    expect(parsePage(null)).toBe(1);
    expect(parsePage("-3")).toBe(1);
    expect(parsePage("2.5")).toBe(1);
    expect(parsePage("abc")).toBe(1);
    expect(parsePage("9", 5)).toBe(5);
  });
});
