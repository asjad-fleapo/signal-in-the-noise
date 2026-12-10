import { describe, expect, it, vi } from "vitest";
import { chance, clampChance, dateLong, dayMonth, duration, inr, istShort, num, opposite, pct } from "./format";

const MINUS = "−";

describe("inr", () => {
  it("uses Indian digit grouping and the rupee sign", () => {
    expect(inr(1001240)).toBe("₹10,01,240");
    expect(inr(1000)).toBe("₹1,000");
    expect(inr(0)).toBe("₹0");
  });

  it("rounds to whole rupees and uses the real minus sign", () => {
    expect(inr(1234.6)).toBe("₹1,235");
    expect(inr(-250000)).toBe(`${MINUS}₹2,50,000`);
  });
});

describe("num", () => {
  it("groups the Indian way with fixed decimals", () => {
    expect(num(26142.35)).toBe("26,142.35");
    expect(num(12345678.9, 1)).toBe("1,23,45,678.9");
    expect(num(5, 0)).toBe("5");
  });

  it("puts a real minus sign in front of negatives", () => {
    expect(num(-1.5)).toBe(`${MINUS}1.50`);
  });
});

describe("pct", () => {
  it("signs positives by default", () => {
    expect(pct(0.42, 2)).toBe("+0.42%");
    expect(pct(3)).toBe("+3.0%");
  });

  it("uses the real minus sign for negatives", () => {
    expect(pct(-0.21, 2)).toBe(`${MINUS}0.21%`);
  });

  it("leaves zero and unsigned values without a plus", () => {
    expect(pct(0)).toBe("0.0%");
    expect(pct(1.5, 1, false)).toBe("1.5%");
  });
});

describe("chance", () => {
  it("reads as 'out of 100' in English and Hindi", () => {
    expect(chance(62)).toBe("62 out of 100");
    expect(chance(62, "hi")).toBe("100 में से 62");
  });

  it("states the opposite chance", () => {
    expect(opposite(62)).toBe(38);
  });

  it("clamps and rounds, warning on out-of-range input", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    expect(clampChance(61.6)).toBe(62);
    expect(warn).not.toHaveBeenCalled();
    expect(clampChance(140)).toBe(100);
    expect(clampChance(-3)).toBe(0);
    expect(clampChance(Number.NaN)).toBe(0);
    expect(warn).toHaveBeenCalledTimes(3);
  });
});

describe("dates in IST", () => {
  const close = "2026-12-09T10:00:00Z"; // 15:30 IST

  it("formats a short IST time whatever the input zone", () => {
    expect(istShort(close)).toBe("9 Dec, 15:30 IST");
    expect(istShort("2026-12-09T15:30:00+05:30")).toBe("9 Dec, 15:30 IST");
    expect(istShort(close, "hi")).toBe("9 दिसं, 15:30 IST");
  });

  it("rolls over to the next IST day", () => {
    expect(istShort("2026-12-31T20:00:00Z")).toBe("1 Jan, 01:30 IST");
  });

  it("formats a calendar date as day and month, without a zone shift", () => {
    expect(dayMonth("2026-12-10")).toBe("10 Dec");
    expect(dayMonth("2027-01-04", "hi")).toBe("4 जन");
  });

  it("formats a long date in both languages", () => {
    expect(dateLong(close)).toBe("9 Dec 2026");
    expect(dateLong(close, "hi")).toBe("9 दिसंबर 2026");
  });
});

describe("duration", () => {
  it("splits seconds into minutes and seconds", () => {
    expect(duration(400)).toBe("6 min 40 s");
    expect(duration(400, "hi")).toBe("6 मि 40 से");
    expect(duration(59)).toBe("0 min 59 s");
  });
});
