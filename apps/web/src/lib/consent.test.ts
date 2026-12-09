import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CONSENT_KEY,
  canPersist,
  clearConsent,
  hasConsent,
  istTimestamp,
  parseConsent,
  readConsent,
  safeNext,
  saveConsent,
  subscribeConsent,
  welcomeUrl,
} from "./consent";

const AT = new Date("2026-12-09T10:01:04Z"); // 15:31:04 IST

/** Make every localStorage call throw, as a locked-down private window does. */
function blockStorage() {
  for (const m of ["getItem", "setItem", "removeItem"] as const) {
    vi.spyOn(Storage.prototype, m).mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
  }
}

afterEach(() => {
  vi.restoreAllMocks();
  clearConsent();
});

describe("consent record", () => {
  it("writes v, accepted_at in IST and lang under dost.consent.v1, and nothing else", () => {
    expect(hasConsent()).toBe(false);
    expect(saveConsent("hi", AT)).toBe(true);
    expect(JSON.parse(localStorage.getItem(CONSENT_KEY) ?? "")).toEqual({
      v: 1,
      accepted_at: "2026-12-09T15:31:04+05:30",
      lang: "hi",
    });
    expect(Object.keys(localStorage)).toEqual([CONSENT_KEY]);
    expect(hasConsent()).toBe(true);
    expect(readConsent()?.lang).toBe("hi");
  });

  it("formats any instant as IST with an explicit offset", () => {
    expect(istTimestamp(new Date("2026-12-31T20:00:00Z"))).toBe("2027-01-01T01:30:00+05:30");
  });

  it("clears only the consent record", () => {
    localStorage.setItem("dost.lang", "hi");
    saveConsent("en", AT);
    clearConsent();
    expect(hasConsent()).toBe(false);
    expect(localStorage.getItem("dost.lang")).toBe("hi");
  });

  it.each([
    ["missing", null],
    ["not JSON", "{oops"],
    ["not an object", "42"],
    ["null", "null"],
    ["wrong version", JSON.stringify({ v: 2, accepted_at: "x", lang: "en" })],
    ["no accepted_at", JSON.stringify({ v: 1, lang: "en" })],
    ["accepted_at not a string", JSON.stringify({ v: 1, accepted_at: 5, lang: "en" })],
  ])("treats a %s value as no consent", (_why, raw) => {
    expect(parseConsent(raw)).toBeNull();
    if (raw !== null) localStorage.setItem(CONSENT_KEY, raw);
    expect(hasConsent()).toBe(false);
  });

  it("falls back to English for an unknown language", () => {
    expect(parseConsent(JSON.stringify({ v: 1, accepted_at: "t", lang: "fr" }))?.lang).toBe("en");
  });

  it("tells subscribers when consent is saved or cleared, until they unsubscribe", () => {
    const fn = vi.fn();
    const off = subscribeConsent(fn);
    saveConsent("en", AT);
    clearConsent();
    expect(fn).toHaveBeenCalledTimes(2);
    off();
    saveConsent("en", AT);
    expect(fn).toHaveBeenCalledTimes(2);
  });
});

describe("blocked storage (private mode)", () => {
  it("keeps consent in memory for the session and reports it was not saved", () => {
    blockStorage();
    expect(canPersist()).toBe(false);
    expect(hasConsent()).toBe(false);
    expect(saveConsent("en", AT)).toBe(false);
    expect(hasConsent()).toBe(true);
    clearConsent();
    expect(hasConsent()).toBe(false);
  });

  it("can persist when storage works", () => {
    expect(canPersist()).toBe(true);
    expect(localStorage.length).toBe(0); // the probe is removed again
  });
});

describe("routing helpers", () => {
  it("remembers the page asked for", () => {
    expect(welcomeUrl("/research/HDFCBANK?tab=verdict")).toBe("/welcome?next=%2Fresearch%2FHDFCBANK%3Ftab%3Dverdict");
  });

  it.each([
    ["/portfolio", "/portfolio"],
    ["/research/HDFCBANK?tab=verdict", "/research/HDFCBANK?tab=verdict"],
    [null, "/"],
    ["", "/"],
    ["portfolio", "/"],
    ["//evil.example", "/"],
    ["/\\evil.example", "/"],
    ["https://evil.example", "/"],
    ["/welcome", "/"],
    ["/welcome?reset=1", "/"],
    ["/welcome/x", "/"],
  ])("sends next=%j to %s", (raw, want) => {
    expect(safeNext(raw)).toBe(want);
  });
});
