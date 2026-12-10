import { describe, expect, it } from "vitest";
import { fmtDuration, fmtInr, fmtTokens, fmtUsd, istClock, istHm, perStock } from "./format";

describe("behind formats (spec 19 §5)", () => {
  it.each([
    [3_100_000, "3.1M"],
    [1_000_000, "1.0M"],
    [420_000, "0.42M"],
    [10_000, "0.01M"],
    [9_999, "9,999"],
    [8_400, "8,400"],
    [0, "0"],
  ])("tokens %d → %s (rule 2)", (n, want) => {
    expect(fmtTokens(n)).toBe(want);
  });

  it.each([
    [38, "38 s"],
    [38.4, "38 s"],
    [4.2, "4.2 s"],
    [4, "4 s"],
    [0.3, "0.3 s"],
    [0, "0 s"],
    [0.02, "< 0.1 s"],
    [59.6, "1 min"],
    [400, "6 min 40 s"],
    [120, "2 min"],
  ])("time %d s → %s (rule 3)", (s, want) => {
    expect(fmtDuration(s)).toBe(want);
  });

  it("writes minutes and seconds in Hindi", () => {
    expect(fmtDuration(400, "hi")).toBe("6 मि 40 से");
    expect(fmtDuration(38, "hi")).toBe("38 से");
  });

  it.each([
    [0, "₹0"],
    [9.4, "₹9.40"],
    [0.6, "₹0.60"],
    [186, "₹186"],
    [186.4, "₹186"],
    [12_400, "₹12,400"],
  ])("rupees %d → %s (rule 4)", (n, want) => {
    expect(fmtInr(n)).toBe(want);
  });

  it("shows the API's dollars with two decimals", () => {
    expect(fmtUsd(2.19)).toBe("$2.19");
  });

  it("divides cost by stocks, and has no answer for zero stocks (rule 1)", () => {
    expect(perStock(186, 40)).toBeCloseTo(4.65);
    expect(perStock(186, 0)).toBeNull();
  });

  it("reads clock times in IST whatever the offset of the input", () => {
    expect(istClock("2026-12-09T15:23:20+05:30")).toBe("15:23:20");
    expect(istClock("2026-12-09T10:00:05Z")).toBe("15:30:05");
    expect(istHm("2026-12-09T10:00:05Z")).toBe("15:30");
    expect(istClock("not a time")).toBe("--:--:--");
  });
});
