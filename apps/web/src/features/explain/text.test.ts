import { describe, expect, it } from "vitest";
import { EXPLAIN_EN, EXPLAIN_HI } from "./components/__fixtures__/explain";
import { cardBlocks, emphasize, highlightFor, shownCount, splitSentences } from "./text";

describe("splitSentences", () => {
  it("splits after . ? ! and the Devanagari danda, and drops blanks", () => {
    expect(splitSentences("One. Two? Three! ")).toEqual(["One.", "Two?", "Three!"]);
    expect(splitSentences("एक। दो।")).toEqual(["एक।", "दो।"]);
    expect(splitSentences("Q2 results, p.4 are in.")).toEqual(["Q2 results, p.4 are in."]);
    expect(splitSentences("   ")).toEqual([]);
  });
});

describe("emphasize", () => {
  it("bolds the chance and the opposite half of the English line", () => {
    expect(emphasize(EXPLAIN_EN.opposite_line)).toEqual([
      { text: "Our AI team thinks there's a ", style: "plain" },
      { text: "62 in 100", style: "chance" },
      { text: " chance it does better than the overall market over the next 4 weeks, ", style: "plain" },
      { text: "which also means a 38 in 100 chance it doesn't.", style: "opposite" },
    ]);
  });

  it("finds '100 में 62' and 'यानी' in the Hindi line", () => {
    const parts = emphasize(EXPLAIN_HI.opposite_line);
    expect(parts.find((p) => p.style === "chance")?.text).toBe("100 में 62");
    expect(parts.find((p) => p.style === "opposite")?.text).toBe("यानी 100 में 38 बार ऐसा नहीं भी हो सकता।");
  });

  it("leaves text plain when neither pattern matches, and handles a leading chance", () => {
    expect(emphasize("Nothing to see.")).toEqual([{ text: "Nothing to see.", style: "plain" }]);
    expect(emphasize("62 in 100")).toEqual([{ text: "62 in 100", style: "chance" }]);
    expect(emphasize("which also means 38 in 100.")).toEqual([
      { text: "which also means 38 in 100.", style: "opposite" },
    ]);
  });
});

describe("highlightFor", () => {
  it("maps spoken sentences one to one, then the two guardrail sentences to the guardrail line", () => {
    expect(highlightFor(0, 8, 6)).toEqual({ kind: "sentence", index: 0 });
    expect(highlightFor(5, 8, 6)).toEqual({ kind: "sentence", index: 5 });
    expect(highlightFor(6, 8, 6)).toEqual({ kind: "guardrail" });
    expect(highlightFor(7, 8, 6)).toEqual({ kind: "guardrail" });
  });

  it("maps one to one when the counts match", () => {
    expect(highlightFor(2, 6, 6)).toEqual({ kind: "sentence", index: 2 });
  });

  it("highlights nothing rather than guess, and nothing when idle or out of range", () => {
    expect(highlightFor(1, 9, 6)).toBeNull();
    expect(highlightFor(null, 8, 6)).toBeNull();
    expect(highlightFor(-1, 8, 6)).toBeNull();
    expect(highlightFor(8, 8, 6)).toBeNull();
  });
});

describe("cardBlocks", () => {
  it("numbers sentences in reading order: paragraphs, opposite line, learning line", () => {
    const blocks = cardBlocks(EXPLAIN_EN.paragraphs, EXPLAIN_EN.opposite_line, "Learn.");
    expect(blocks.map((b) => b.label)).toEqual(["business", "risk", "chance"]);
    expect(blocks[0].sentences.map((s) => s.index)).toEqual([0, 1, 2]);
    expect(blocks[1].sentences.map((s) => s.index)).toEqual([3]);
    expect(blocks[2].sentences.map((s) => s.index)).toEqual([4]);
    expect(blocks[2].learning).toEqual([{ index: 5, text: "Learn." }]);
    expect(blocks[2].paragraph).toBeNull();
    expect(shownCount(blocks)).toBe(6);
  });

  it("labels a third paragraph 'also'", () => {
    const blocks = cardBlocks(["A.", "B.", "C."], "D.", "E.");
    expect(blocks.map((b) => b.label)).toEqual(["business", "risk", "also", "chance"]);
    expect(blocks[2].paragraph).toBe(2);
  });

  it("matches the fixture's spoken text: shown + 2 guardrail sentences", () => {
    for (const card of [EXPLAIN_EN, EXPLAIN_HI]) {
      const shown = shownCount(cardBlocks(card.paragraphs, card.opposite_line, "Learn."));
      expect(splitSentences(card.speech_text)).toHaveLength(shown + 2);
    }
  });
});
