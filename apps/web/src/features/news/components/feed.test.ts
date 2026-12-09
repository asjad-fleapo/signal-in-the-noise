import { afterEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import { FAKE, FILING, HYPE, ITEMS, RUMOUR, TRICK, VERIFIED, feedItem } from "./__fixtures__/feed";
import {
  arrivedAt,
  countItems,
  domainOf,
  parseTicker,
  parseTrust,
  reasonSentence,
  runningShockId,
  shockLink,
  sortItems,
  visibleItems,
} from "./feed";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("URL filters", () => {
  it("reads a known trust and treats anything else as all", () => {
    expect(parseTrust("rejected")).toBe("rejected");
    expect(parseTrust("injection")).toBe("injection");
    expect(parseTrust(null)).toBe("all");
    expect(parseTrust("REJECTED")).toBe("all");
    expect(parseTrust("<script>")).toBe("all");
  });

  it("reads an NSE-style ticker, upper-cased, and refuses anything else", () => {
    expect(parseTicker("tcs")).toBe("TCS");
    expect(parseTicker(" M&M ")).toBe("M&M");
    expect(parseTicker(null)).toBeNull();
    expect(parseTicker("")).toBeNull();
    expect(parseTicker("../etc")).toBeNull();
    expect(parseTicker("A".repeat(21))).toBeNull();
  });
});

describe("ordering and filtering", () => {
  it("groups verified, unverified, rejected, injection, newest first inside a group", () => {
    expect(sortItems(ITEMS).map((i) => i.id)).toEqual([VERIFIED.id, FILING.id, RUMOUR.id, FAKE.id, HYPE.id, TRICK.id]);
  });

  it("does not change the input array", () => {
    const copy = [...ITEMS];
    sortItems(ITEMS);
    expect(ITEMS).toEqual(copy);
  });

  it("filters by trust and by ticker", () => {
    expect(visibleItems(ITEMS, "rejected", null).map((i) => i.id)).toEqual([FAKE.id, HYPE.id]);
    expect(visibleItems(ITEMS, "all", "TCS").map((i) => i.id)).toEqual([RUMOUR.id, TRICK.id]);
    expect(visibleItems(ITEMS, "verified", "TCS")).toEqual([]);
  });

  it("counts per trust", () => {
    expect(countItems(ITEMS)).toEqual({ verified: 2, unverified: 1, rejected: 2, injection: 1 });
    expect(countItems([])).toEqual({ verified: 0, unverified: 0, rejected: 0, injection: 0 });
  });
});

describe("row fields", () => {
  it("prefers trust_reason, then the first failed check, then the first check", () => {
    expect(reasonSentence(VERIFIED)).toBe(VERIFIED.trust_reason);
    expect(reasonSentence(HYPE)).toBe("Hype words found");
    expect(reasonSentence(feedItem({ trust_reason: " ", reasons: [{ ok: null, text: "Waiting" }] }))).toBe("Waiting");
    expect(reasonSentence(feedItem({ trust_reason: "", reasons: [] }))).toBe("");
  });

  it("gives the domain of http(s) links only", () => {
    expect(domainOf("https://www.rbi.org.in/x?y=1")).toBe("www.rbi.org.in");
    expect(domainOf("http://example.com")).toBe("example.com");
    expect(domainOf("javascript:alert(1)")).toBeNull();
    expect(domainOf("data:text/html,hi")).toBeNull();
    expect(domainOf("not a url")).toBeNull();
    expect(domainOf(null)).toBeNull();
  });

  it("says today's time in IST, else the date, in either language", () => {
    const now = new Date("2026-12-04T12:00:00+05:30");
    expect(arrivedAt("2026-12-04T10:05:00+05:30", "en", now)).toEqual({ today: "10:05" });
    expect(arrivedAt("2026-12-03T23:59:00+05:30", "en", now)).toEqual({ date: "3 Dec" });
    expect(arrivedAt("2026-10-17T19:00:00+05:30", "hi", now)).toEqual({ date: "17 अक्टू" });
    // 20:00 UTC on the 3rd is already 01:30 on the 4th in IST.
    expect(arrivedAt("2026-12-03T20:00:00Z", "en", now)).toEqual({ today: "01:30" });
  });

  it("links a row to its check only for a well-formed shock id", () => {
    expect(shockLink(FAKE)).toBe("/shock/shk_0002");
    expect(shockLink(VERIFIED)).toBeNull();
    expect(shockLink(feedItem({ shock_id: "../admin" }))).toBeNull();
  });
});

describe("runningShockId", () => {
  const run = (over: object) => ({ id: 1, kind: "shock", status: "running", shock: { id: "shk_0009" }, ...over });

  it("finds the running shock in the runs list", async () => {
    mockFetch({
      "/api/runs?limit=10": () => jsonResponse({ runs: [run({ status: "done", shock: { id: "shk_0001" } }), run({})] }),
    });
    await expect(runningShockId()).resolves.toBe("shk_0009");
  });

  it("returns null for no running shock, a bad id or a failed request", async () => {
    mockFetch({ "/api/runs?limit=10": () => jsonResponse({ runs: [run({ kind: "full" })] }) });
    await expect(runningShockId()).resolves.toBeNull();
    mockFetch({ "/api/runs?limit=10": () => jsonResponse({ runs: [run({ shock: { id: "javascript:x" } })] }) });
    await expect(runningShockId()).resolves.toBeNull();
    mockFetch({ "/api/runs?limit=10": () => jsonResponse({ runs: [run({ shock: null })] }) });
    await expect(runningShockId()).resolves.toBeNull();
    mockFetch({});
    await expect(runningShockId()).resolves.toBeNull();
  });
});
