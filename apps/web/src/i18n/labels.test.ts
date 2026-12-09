import { describe, expect, it } from "vitest";
import { SUPPORT_LABELS, TRUST_LABELS } from "./labels";

describe("trust and support labels", () => {
  it("cover every trust state with an icon, a tone and both languages", () => {
    expect(Object.keys(TRUST_LABELS).sort()).toEqual(["injection", "rejected", "unverified", "verified"]);
    for (const { icon, tone, label } of Object.values(TRUST_LABELS)) {
      expect(icon).toMatch(/^i-/);
      expect(tone).toMatch(/^tb-/);
      expect(label.en.trim()).not.toBe("");
      expect(label.hi.trim()).not.toBe("");
    }
  });

  it("cover every claim support level in both languages", () => {
    expect(Object.keys(SUPPORT_LABELS).sort()).toEqual(["cut", "opinion", "reworded", "supported"]);
    for (const { tone, label } of Object.values(SUPPORT_LABELS)) {
      expect(tone).toMatch(/^cs-/);
      expect(label.en.trim()).not.toBe("");
      expect(label.hi.trim()).not.toBe("");
    }
  });

  it("never reuse a tone, so each state looks different", () => {
    const tones = Object.values(TRUST_LABELS).map((l) => l.tone);
    expect(new Set(tones).size).toBe(tones.length);
  });
});
