import { describe, expect, it } from "vitest";
import { AGENT_LABELS, CHECK_STATES, KIT_COPY, METER_STATES, SUPPORT_LABELS, TAGS, TRUST_LABELS, kit } from "./labels";

/** Every string anywhere inside a value, however deeply nested. */
function strings(v: unknown): string[] {
  if (typeof v === "string") return [v];
  if (v && typeof v === "object") return Object.values(v).flatMap(strings);
  return [];
}

const ALL = { AGENT_LABELS, CHECK_STATES, KIT_COPY, METER_STATES, SUPPORT_LABELS, TAGS, TRUST_LABELS };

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

  it("cover every claim support level with a glyph in both languages", () => {
    expect(Object.keys(SUPPORT_LABELS).sort()).toEqual(["cut", "opinion", "reworded", "supported"]);
    for (const { tone, glyph, label } of Object.values(SUPPORT_LABELS)) {
      expect(tone).toMatch(/^cs-/);
      expect(glyph.trim()).not.toBe("");
      expect(label.en.trim()).not.toBe("");
      expect(label.hi.trim()).not.toBe("");
    }
  });

  it("never reuse a tone, so each state looks different", () => {
    const tones: string[][] = [
      Object.values(TRUST_LABELS).map((l) => l.tone),
      Object.values(SUPPORT_LABELS).map((l) => l.tone),
    ];
    for (const t of tones) expect(new Set(t).size).toBe(t.length);
  });
});

describe("kit labels", () => {
  it("give every agent, meter state and check state words in both languages", () => {
    expect(Object.keys(AGENT_LABELS).sort()).toEqual(["bear", "bull", "judge", "skeptic"]);
    expect(Object.keys(METER_STATES).sort()).toEqual(["breach", "near", "ok"]);
    expect(Object.keys(CHECK_STATES).sort()).toEqual(["fail", "ok", "pending", "warn"]);
    for (const words of [
      ...Object.values(AGENT_LABELS).flatMap((a) => [a.name, a.role]),
      ...Object.values(METER_STATES).map((s) => s.label),
      ...Object.values(CHECK_STATES).map((s) => s.label),
      ...Object.values(KIT_COPY),
    ]) {
      expect(words.en.trim()).not.toBe("");
      expect(words.hi.trim()).not.toBe("");
    }
  });

  it("give each meter state its own icon, so state is never colour alone", () => {
    const icons = Object.values(METER_STATES).map((s) => s.icon);
    expect(new Set(icons).size).toBe(icons.length);
  });

  it("use the same placeholders in English and Hindi", () => {
    const vars = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    for (const { en, hi } of Object.values(KIT_COPY)) expect(vars(hi)).toEqual(vars(en));
  });

  it("keep the tags in Latin capitals", () => {
    for (const tag of Object.values(TAGS)) expect(tag).toMatch(/^[A-Z]+$/);
  });

  it("fill placeholders and leave strings without them alone", () => {
    expect(kit("receiptAria", "en", { label: "S1", chip: "Q2 results, p.4" })).toBe("Receipt S1: Q2 results, p.4");
    expect(kit("inHundred", "hi", { n: 38 })).toBe("100 में से 38");
    expect(kit("close", "en")).toBe("Close");
  });
});

describe("banned words", () => {
  it.each(["buy", "sell", "guaranteed"])("no kit string contains %s", (word) => {
    const hits = strings(ALL).filter((s) => s.toLowerCase().includes(word));
    expect(hits).toEqual([]);
  });
});
