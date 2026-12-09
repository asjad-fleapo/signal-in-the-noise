import { afterEach, describe, expect, it, vi } from "vitest";
import type { Claim } from "@/types";
import { RECEIPTS, RESEARCH, receipt } from "./__fixtures__/research";
import {
  claimReceipts,
  claimsCiting,
  initials,
  isOfficial,
  parseTab,
  readCounts,
  shownSupport,
  slicePassage,
  weight,
} from "./logic";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("slicePassage", () => {
  const text = "Before. The exact line. After.";

  it("cuts the exact substring at the offsets", () => {
    expect(slicePassage(text, "The exact line.", 8, 23)).toEqual({
      before: "Before. ",
      quote: "The exact line.",
      after: " After.",
      alone: false,
    });
  });

  it("falls back to searching when the offsets are wrong", () => {
    expect(slicePassage(text, "The exact line.", 0, 5)).toEqual({
      before: "Before. ",
      quote: "The exact line.",
      after: " After.",
      alone: false,
    });
    expect(slicePassage(text, "The exact line.", 20, 99).before).toBe("Before. ");
  });

  it("shows the quote alone when it is not in the text", () => {
    expect(slicePassage(text, "Missing.", 0, 8)).toEqual({ before: "", quote: "Missing.", after: "", alone: true });
    expect(slicePassage(text, "", 3, 3).alone).toBe(true);
  });

  it("keeps markup as plain text", () => {
    const html = "<b>x</b> <img src=x onerror=alert(1)>";
    expect(slicePassage(html, "<img src=x onerror=alert(1)>", 9, html.length).quote).toBe(
      "<img src=x onerror=alert(1)>",
    );
  });
});

describe("claim display rules", () => {
  const claim = (support: Claim["support"], receipts: string[]): Claim => ({
    id: "c_x",
    agent: "bull",
    text: "t",
    original_text: null,
    support,
    support_note: null,
    receipts,
  });

  it("shows a checked claim without receipts as cut and warns", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    expect(shownSupport(claim("supported", []))).toBe("cut");
    expect(shownSupport(claim("reworded", []))).toBe("cut");
    expect(warn).toHaveBeenCalledWith("claim without receipt", "c_x");
    expect(shownSupport(claim("supported", ["S1"]))).toBe("supported");
    expect(shownSupport(claim("opinion", []))).toBe("opinion");
  });

  it("never draws chips for opinion or cut, and skips unknown labels", () => {
    expect(claimReceipts(claim("cut", ["S1"]), "cut", RECEIPTS)).toEqual([]);
    expect(claimReceipts(claim("opinion", ["S1"]), "opinion", RECEIPTS)).toEqual([]);
    expect(claimReceipts(claim("supported", ["S2", "S9"]), "supported", RECEIPTS).map((r) => r.label)).toEqual(["S2"]);
  });
});

describe("claimsCiting", () => {
  it("lists findings first, then agents in debate order, without cut claims or duplicates", () => {
    const doc = { ...RESEARCH, claims: [...RESEARCH.claims, RESEARCH.findings[0]] };
    expect(claimsCiting(doc, "S1").map((c) => c.id)).toEqual(["c_01", "c_05", "c_06"]);
    expect(claimsCiting(doc, "S3")).toEqual([]);
  });
});

describe("readCounts", () => {
  it("counts distinct filing pages and distinct other sources", () => {
    const news = receipt("S4", "News text.", "News");
    news.source = { ...news.source, id: "src_news", kind: "news" };
    const samePage = receipt("S1", "Other chunk on page one.", "Other");
    expect(readCounts([...RECEIPTS, samePage, news])).toEqual({ filing: 3, news: 1 });
  });
});

describe("small helpers", () => {
  it("parses the tab", () => {
    expect(parseTab("verdict")).toBe("verdict");
    expect(parseTab("team")).toBe("team");
    expect(parseTab(null)).toBe("team");
    expect(parseTab("<script>")).toBe("team");
  });

  it("formats weights", () => {
    expect(weight(6)).toBe("6%");
    expect(weight(3.8)).toBe("3.8%");
  });

  it("makes initials", () => {
    expect(initials("HDFC Bank")).toBe("HB");
    expect(initials("  Infosys ")).toBe("I");
    expect(initials("Tata Consultancy Services")).toBe("TC");
  });

  it("calls only verified filings and RBI releases official", () => {
    const s = RECEIPTS[0].source;
    expect(isOfficial(s)).toBe(true);
    expect(isOfficial({ ...s, kind: "rbi" })).toBe(true);
    expect(isOfficial({ ...s, kind: "news" })).toBe(false);
    expect(isOfficial({ ...s, trust: "unverified" })).toBe(false);
  });
});
