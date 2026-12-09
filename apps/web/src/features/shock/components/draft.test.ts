import { describe, expect, it } from "vitest";
import { MAX_UPLOAD_BYTES } from "@/lib/api";
import { PRESETS, presetByKey } from "./constants";
import { draftError, draftFromPreset, emptyDraft, fileError, linkDomain, toFormData } from "./draft";
import { RATE_HIKE, finalResult } from "./__fixtures__/shockEvents";
import { clock, costInr, stepSeconds } from "./format";

const pdf = (size: number, name = "note.pdf", type = "application/pdf") => {
  const f = new File(["x"], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

describe("draftError", () => {
  it("text: empty, under 8 visible characters, over 4,000, or fine", () => {
    expect(draftError({ ...emptyDraft(), text: "   \n " })).toBe("empty");
    expect(draftError({ ...emptyDraft(), text: "a b c d e f g" })).toBe("short"); // 7 non-space characters
    expect(draftError({ ...emptyDraft(), text: "abcdefgh" })).toBeNull();
    expect(draftError({ ...emptyDraft(), text: "a".repeat(4_000) })).toBeNull();
    expect(draftError({ ...emptyDraft(), text: "a".repeat(4_001) })).toBe("long");
  });

  it("link: empty, not a web link, or fine", () => {
    expect(draftError({ ...emptyDraft("link"), url: "  " })).toBe("empty");
    expect(draftError({ ...emptyDraft("link"), url: "rbi.org.in" })).toBe("url");
    expect(draftError({ ...emptyDraft("link"), url: "javascript:alert(1)" })).toBe("url");
    expect(draftError({ ...emptyDraft("link"), url: " https://rbi.org.in/x " })).toBeNull();
  });

  it("pdf: nothing chosen, the sample, a good file, a wrong or oversized file", () => {
    expect(draftError(emptyDraft("pdf"))).toBe("empty");
    expect(draftError(draftFromPreset(presetByKey("trick_pdf")))).toBeNull();
    expect(draftError({ ...emptyDraft("pdf"), file: pdf(1_000) })).toBeNull();
    expect(draftError({ ...emptyDraft("pdf"), file: pdf(MAX_UPLOAD_BYTES + 1) })).toBe("size");
    expect(draftError({ ...emptyDraft("pdf"), file: pdf(10, "a.docx", "application/msword") })).toBe("type");
  });
});

describe("fileError", () => {
  it("accepts a PDF by type or by name, up to 5 MB", () => {
    expect(fileError(pdf(MAX_UPLOAD_BYTES))).toBeNull();
    expect(fileError(pdf(10, "SCAN.PDF", ""))).toBeNull();
    expect(fileError(pdf(10, "x.png", "image/png"))).toBe("type");
    expect(fileError(pdf(MAX_UPLOAD_BYTES + 1))).toBe("size");
  });
});

describe("toFormData", () => {
  it("an untouched preset sends only the preset key", () => {
    const form = toFormData(draftFromPreset(presetByKey("rate_hike")), "rate_hike");
    expect([...form.keys()]).toEqual(["preset"]);
    expect(form.get("preset")).toBe("rate_hike");
  });

  it("text is sent exactly as typed, with the claimed source", () => {
    const d = { ...draftFromPreset(presetByKey("rate_hike")), text: "  RBI  hikes  " };
    const form = toFormData(d, null);
    expect(form.get("text")).toBe("  RBI  hikes  ");
    expect(form.get("claimed_source")).toBe("rbi.org.in");
    const fwd = toFormData(draftFromPreset(presetByKey("fake_fraud")), null);
    expect(fwd.get("claimed_source")).toBe("WhatsApp forward");
    expect([...toFormData({ ...emptyDraft(), text: "plain text" }, null).keys()]).toEqual(["text"]);
  });

  it("only the active mode's value is sent", () => {
    const d = { ...emptyDraft("link"), text: "left over", url: " https://nse.in/a " };
    const form = toFormData(d, null);
    expect([...form.keys()]).toEqual(["url"]);
    expect(form.get("url")).toBe("https://nse.in/a");
    const file = pdf(10);
    expect((toFormData({ ...emptyDraft("pdf"), file }, null).get("file") as File).name).toBe("note.pdf");
    expect([...toFormData(emptyDraft("pdf"), null).keys()]).toEqual([]);
  });
});

describe("helpers", () => {
  it("linkDomain only for web links", () => {
    expect(linkDomain("https://www.rbi.org.in/press")).toBe("www.rbi.org.in");
    expect(linkDomain("not a link")).toBeNull();
  });

  it("presets: three, each found by key; an unknown key throws", () => {
    expect(PRESETS.map((p) => p.key)).toEqual(["rate_hike", "fake_fraud", "trick_pdf"]);
    expect(() => presetByKey("nope" as never)).toThrow("unknown preset");
  });

  it("formats money, the clock and step times", () => {
    expect(costInr(5.8)).toBe("₹5.80");
    expect(costInr(0)).toBe("₹0.00");
    expect(costInr(186.4)).toBe("₹186");
    expect(clock(21)).toBe("0:21");
    expect(clock(125.9)).toBe("2:05");
    expect(clock(-3)).toBe("0:00");
    expect(stepSeconds(100)).toBe("0.1");
    expect(stepSeconds(20)).toBe("0.1");
    expect(stepSeconds(6_000)).toBe("6");
  });

  it("a recording must end with done", () => {
    expect(finalResult(RATE_HIKE).outcome).toBe("changed");
    expect(() => finalResult(RATE_HIKE.slice(0, 2))).toThrow("does not end with done");
  });
});
