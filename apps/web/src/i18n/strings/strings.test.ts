import { describe, expect, it } from "vitest";
import { defineStrings } from "./define";
import { NAMESPACES, areaStrings } from "./index";

describe("string namespaces", () => {
  it.each(Object.entries(NAMESPACES))("%s: Hindi has exactly the English keys, none empty", (_area, dict) => {
    expect(Object.keys(dict.hi).sort()).toEqual(Object.keys(dict.en).sort());
    for (const text of Object.values(dict.hi)) expect(text.trim()).not.toBe("");
    for (const text of Object.values(dict.en)) expect(text.trim()).not.toBe("");
  });

  it("flattens every namespace to area.key", () => {
    const en = areaStrings("en");
    const hi = areaStrings("hi");
    expect(en["state.emptyTitle"]).toBe(NAMESPACES.state.en.emptyTitle);
    expect(hi["state.emptyTitle"]).toBe(NAMESPACES.state.hi.emptyTitle);
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });

  it("keeps the same {placeholders} in both languages", () => {
    const en = areaStrings("en");
    const hi = areaStrings("hi");
    const vars = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    for (const key of Object.keys(en) as (keyof typeof en)[]) expect(vars(hi[key])).toEqual(vars(en[key]));
  });

  it("defineStrings keeps both tables as given", () => {
    expect(defineStrings({ a: "A" }, { a: "अ" })).toEqual({ en: { a: "A" }, hi: { a: "अ" } });
  });
});
