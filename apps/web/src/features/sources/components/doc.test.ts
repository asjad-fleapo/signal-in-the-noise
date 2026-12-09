import { describe, expect, it } from "vitest";
import { sourceView } from "./__fixtures__/source";
import {
  citedPages,
  claimHref,
  cleanTicker,
  focusIndex,
  highlights,
  istDateTime,
  joinList,
  rowsFor,
  safeUrl,
  shortSha,
  splitQuote,
  tagLabel,
  ticks,
  type UsedInRow,
} from "./doc";

const row = (ticker: string, label: string, claim_id = "c_1"): UsedInRow => ({
  ticker,
  claim_id,
  claim_text: "x",
  support: "supported",
  label,
  agent: "bull",
});

describe("splitQuote", () => {
  it("cuts the text at the stored offsets", () => {
    expect(splitQuote("abc NIM 3.46% def", 4, 13)).toEqual({ before: "abc ", quote: "NIM 3.46%", after: " def" });
  });

  it("counts code points like Python, so an emoji before the quote does not shift it", () => {
    // "📈" is one code point but two UTF-16 units.
    expect(splitQuote("📈 up 5%", 2, 4)).toEqual({ before: "📈 ", quote: "up", after: " 5%" });
  });

  it.each([
    [undefined, 3],
    [2, undefined],
    [-1, 3],
    [3, 3],
    [4, 2],
    [0, 99],
    [0.5, 2],
  ])("leaves the text unmarked for bad offsets (%s, %s)", (start, end) => {
    expect(splitQuote("hello", start, end)).toEqual({ before: "hello", quote: null, after: "" });
  });
});

describe("highlights", () => {
  it("lists cited blocks in page order with their margin label", () => {
    const v = sourceView();
    const shuffled = [...v.pages].reverse();
    const list = highlights(shuffled, v.used_in, null);
    expect(list.map((h) => [h.page, h.block, h.label])).toEqual([
      [4, 2, "S1"],
      [7, 1, "S2"],
    ]);
    expect(citedPages(list)).toEqual([4, 7]);
  });

  it("treats a cited block with no labels as an unlabelled highlight", () => {
    const list = highlights(
      [{ page: 1, blocks: [{ passage_id: "p", kind: "para", text: "t", cited: true }] }],
      [],
      null,
    );
    expect(list).toEqual([{ key: "1:0", page: 1, block: 0, labels: [], label: "" }]);
  });
});

describe("tagLabel", () => {
  const used = [row("TCS", "S4"), row("HDFCBANK", "S2")];
  it("prefers the label the query's ticker uses", () => {
    expect(tagLabel(["S4", "S2"], used, "HDFCBANK")).toBe("S2");
  });
  it("falls back to the first label without a ticker or a match", () => {
    expect(tagLabel(["S4", "S2"], used, null)).toBe("S4");
    expect(tagLabel(["S4", "S2"], used, "INFY")).toBe("S4");
    expect(tagLabel([], used, null)).toBe("");
  });
});

describe("focusIndex", () => {
  const list = highlights(sourceView().pages, [], null);
  it("finds the receipt, else the first highlight", () => {
    expect(focusIndex(list, "S2")).toBe(1);
    expect(focusIndex(list, "S9")).toBe(0);
    expect(focusIndex(list, null)).toBe(0);
  });
});

describe("rowsFor", () => {
  const used = [row("TCS", "S1", "a"), row("HDFCBANK", "S1", "b"), row("HDFCBANK", "S2", "c")];
  const [s1] = highlights(sourceView().pages, used, null);
  it("keeps the focused label's rows, the query's ticker first", () => {
    expect(rowsFor(used, s1, "HDFCBANK").map((r) => r.claim_id)).toEqual(["b", "a"]);
    expect(rowsFor(used, s1, null).map((r) => r.claim_id)).toEqual(["a", "b"]);
  });
  it("is empty with no highlight", () => {
    expect(rowsFor(used, undefined, null)).toEqual([]);
  });
});

describe("ticks", () => {
  it("shows every page up to 40", () => {
    expect(ticks(5, [2])).toEqual([1, 2, 3, 4, 5]);
  });
  it("is empty for a web page", () => {
    expect(ticks(null, [])).toEqual([]);
    expect(ticks(0, [])).toEqual([]);
  });
  it("keeps cited pages plus first and last above 40, with gaps", () => {
    expect(ticks(60, [2, 30, 31, 99])).toEqual([1, 2, "gap", 30, 31, "gap", 60]);
  });
});

describe("formatting helpers", () => {
  it("shortens the fingerprint to 8…8", () => {
    expect(shortSha("9f2c41e70123456789abcdef0123456789abcdef0123456789abcdefb3a0d85c")).toBe("9f2c41e7…b3a0d85c");
    expect(shortSha("abc")).toBe("abc");
  });

  it("joins a list with the language's and", () => {
    expect(joinList([], "and")).toBe("");
    expect(joinList([4], "and")).toBe("4");
    expect(joinList([4, 7], "and")).toBe("4 and 7");
    expect(joinList([4, 7, 9], "और")).toBe("4, 7 और 9");
  });

  it("prints the fetch time in IST", () => {
    expect(istDateTime("2026-12-09T09:54:00Z", "en")).toBe("9 Dec 2026, 15:24 IST");
    expect(istDateTime("2026-12-09T18:40:00Z", "en")).toBe("10 Dec 2026, 00:10 IST");
    expect(istDateTime("2026-12-09T09:54:00Z", "hi")).toMatch(/2026, 15:24 IST$/);
    expect(istDateTime("not a date", "en")).toBe("not a date");
  });
});

describe("safeUrl", () => {
  it("keeps http(s) links only", () => {
    expect(safeUrl("https://www.nseindia.com/a.pdf")).toBe("https://www.nseindia.com/a.pdf");
    expect(safeUrl("http://rbi.org.in/x")).toBe("http://rbi.org.in/x");
    expect(safeUrl("javascript:alert(1)")).toBeNull();
    expect(safeUrl("data:text/html,<b>x</b>")).toBeNull();
    expect(safeUrl("not a url")).toBeNull();
    expect(safeUrl(null)).toBeNull();
  });
});

describe("cleanTicker and claimHref", () => {
  it("accepts NSE-looking symbols only", () => {
    expect(cleanTicker("HDFCBANK")).toBe("HDFCBANK");
    expect(cleanTicker("M&M")).toBe("M&M");
    expect(cleanTicker("<script>")).toBeNull();
    expect(cleanTicker("hdfcbank")).toBeNull();
    expect(cleanTicker(null)).toBeNull();
  });

  it("links to the claim on the research Team tab", () => {
    expect(claimHref("M&M", "c_05")).toBe("/research/M%26M?tab=team#c_05");
  });
});
