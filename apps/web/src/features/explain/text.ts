/**
 * Pure text rules for the Explain card (spec 17 Logic 5-6, spec 18 Logic 10-11).
 * Kept apart from React so the sentence maths can be tested on its own.
 */

/** Sentence split used for both the shown card and the spoken text: after `. ? !` or the Devanagari `।`. */
const SENTENCE_END = /(?<=[.?!।])\s+/;
/** The chance inside the opposite line: "62 in 100" (EN) or "100 में 62" (HI). */
const CHANCE = /\d+ in 100|100 में \d+/;
/** Where the opposite chance starts: everything from here to the end is bold. */
const OPPOSITE_START = /which also means|यानी/;
/** The spoken text ends with this many guardrail sentences that are not on the card (spec 18 Logic 10). */
export const SPOKEN_GUARDRAIL_SENTENCES = 2;

/** Split text into trimmed, non-empty sentences. */
export function splitSentences(text: string): string[] {
  return text
    .split(SENTENCE_END)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** One piece of a sentence and how to style it. */
export interface Part {
  text: string;
  style: "plain" | "chance" | "opposite";
}

/**
 * Emphasis inside the opposite line: the first "N in 100" in indigo bold, and the opposite half in bold.
 * If neither pattern matches the text comes back plain, untouched.
 */
export function emphasize(text: string): Part[] {
  const parts: Part[] = [];
  const opp = OPPOSITE_START.exec(text);
  const head = opp ? text.slice(0, opp.index) : text;
  const chance = CHANCE.exec(head);
  if (chance) {
    if (chance.index > 0) parts.push({ text: head.slice(0, chance.index), style: "plain" });
    parts.push({ text: chance[0], style: "chance" });
    const rest = head.slice(chance.index + chance[0].length);
    if (rest) parts.push({ text: rest, style: "plain" });
  } else if (head) {
    parts.push({ text: head, style: "plain" });
  }
  if (opp) parts.push({ text: text.slice(opp.index), style: "opposite" });
  return parts;
}

/** Where spoken sentence `i` is on screen: a card sentence, the guardrail line, or nowhere. */
export type Highlight = { kind: "sentence"; index: number } | { kind: "guardrail" } | null;

/**
 * Map the spoken sentence index to what is highlighted (spec 18 Logic 11).
 * Spoken = shown + 2 guardrail sentences: the first `shown` map one to one, the last two light the guardrail line.
 * Same count: one to one. Any other shape: highlight nothing rather than guess.
 */
export function highlightFor(spoken: number | null, spokenCount: number, shownCount: number): Highlight {
  if (spoken === null || spoken < 0 || spoken >= spokenCount) return null;
  const extra = spokenCount - shownCount;
  if (extra !== 0 && extra !== SPOKEN_GUARDRAIL_SENTENCES) return null;
  return spoken < shownCount ? { kind: "sentence", index: spoken } : { kind: "guardrail" };
}

/** Card text longer than this many characters drops from 23px to 21px so the card never scrolls (spec 17 §6). */
export const LONG_TEXT_CHARS = 520;

/** A shown sentence and its place in reading order (the `data-s` index). */
export interface Shown {
  index: number;
  text: string;
}

/** One labelled block of the card: a paragraph, or the chance with the learning line under it. */
export interface CardBlock {
  label: "business" | "risk" | "also" | "chance";
  /** Index into `paragraphs` (for the receipt chips), or null for the chance block. */
  paragraph: number | null;
  sentences: Shown[];
  /** Only on the chance block: the learning line, in bold. */
  learning: Shown[];
}

const PARAGRAPH_LABELS = ["business", "risk"] as const;

/** Blocks in reading order: paragraphs, then the opposite line, then the learning line (spec 17 Logic 6). */
export function cardBlocks(paragraphs: readonly string[], oppositeLine: string, learning: string): CardBlock[] {
  let next = 0;
  const number = (text: string): Shown[] =>
    splitSentences(text).map((s) => {
      next += 1;
      return { index: next - 1, text: s };
    });
  const blocks: CardBlock[] = paragraphs.map((p, i) => ({
    label: i < PARAGRAPH_LABELS.length ? PARAGRAPH_LABELS[i] : "also",
    paragraph: i,
    sentences: number(p),
    learning: [],
  }));
  const chance = number(oppositeLine);
  blocks.push({ label: "chance", paragraph: null, sentences: chance, learning: number(learning) });
  return blocks;
}

/** How many sentences the card shows. */
export function shownCount(blocks: readonly CardBlock[]): number {
  return blocks.reduce((n, b) => n + b.sentences.length + b.learning.length, 0);
}
