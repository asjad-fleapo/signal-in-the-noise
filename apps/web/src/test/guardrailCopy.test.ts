/**
 * Copy audit (guardrails.md §1-§2, spec 01 §8): no UI string, in English or Hindi, tells the reader to buy,
 * sell or hold, says "you should", or promises a result. Scans the shell tables, every screen namespace and
 * the kit labels, so a banned word added anywhere fails the build. The fixed disclosures are the only strings
 * allowed to contain "guarantee" / "advice"-style words, and only in their negated form.
 */
import { describe, expect, it } from "vitest";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import * as labels from "@/i18n/labels";
import { NAMESPACES } from "@/i18n/strings";

interface Banned {
  name: string;
  re: RegExp;
  /** Return true when this particular match is allowed (a negation such as "we don't tip"). */
  allow?: (text: string, index: number) => boolean;
}

/** "tip" only in a negation: "not a", "no", "don't", "never" within the 12 characters before it. */
const negatedBefore = (text: string, index: number) =>
  /\b(not a|no|don['’]t|never)\b/i.test(text.slice(Math.max(0, index - 12), index));
/** Hindi "टिप" only when "नहीं" follows within 12 characters. */
const negatedAfter = (text: string, index: number) => text.slice(index, index + 4 + 12).includes("नहीं");

/** The subset of copy_rules.BANNED that static UI text must never contain (guardrails.md §2). */
const BANNED: Banned[] = [
  { name: "buy / sell / hold", re: /\b(strong\s+)?(buy|sell|hold)\b/gi },
  { name: "you should", re: /\b(you|investors?|one) (should|must|need to|ought to)\b/gi },
  {
    name: "we recommend",
    re: /\b(we|i) (recommend|advise|suggest)\b|\brecommendations?\b|\bour (call|pick|top pick)\b/gi,
  },
  {
    name: "price target / stop-loss",
    re: /\b(target price|price target|stop[- ]?loss|entry (point|price)|exit (point|price))\b/gi,
  },
  { name: "guaranteed", re: /\b(guarantee[ds]?|assured|sure[- ]?shot|risk[- ]?free|can['’]?t lose|no[- ]risk)\b/gi },
  {
    name: "will rise / fall",
    re: /\b(will|is going to|is set to|bound to)\s+(rise|fall|go up|go down|double|triple|rally|crash)\b/gi,
  },
  { name: "hype", re: /\b(multibagger|jackpot|\d+\s?x returns?|get rich|easy money)\b/gi },
  { name: "tip", re: /\b(hot )?tips?\b/gi, allow: negatedBefore },
  { name: "your money", re: /\byour (money|investment|returns|profit)\b/gi },
  { name: "खरीदें / बेचें", re: /(खरीदें|खरीदिए|खरीद लें|खरीद लो|ख़रीदें|ख़रीदिए|बेचें|बेच दें|बेच दो|होल्ड करें)/g },
  { name: "आपको … चाहिए", re: /(आपको|निवेशकों को).{0,20}(चाहिए|करना होगा)/g },
  {
    name: "गारंटी",
    re: /(गारंटी|गारंटीड|पक्का (मुनाफ़ा|मुनाफा|रिटर्न)|पक्की कमाई|निश्चित (लाभ|रिटर्न)|बिना जोखिम|जोखिम[- ]मुक्त)/g,
  },
  { name: "टारगेट प्राइस", re: /(टारगेट प्राइस|लक्ष्य मूल्य|स्टॉप[- ]?लॉस)/g },
  { name: "ज़रूर बढ़ेगा", re: /(ज़रूर|जरूर|पक्का|निश्चित रूप से) (बढ़ेगा|गिरेगा|चढ़ेगा|ऊपर जाएगा)/g },
  { name: "मल्टीबैगर", re: /(मल्टीबैगर|दोगुना हो जाएगा|तीन गुना|जैकपॉट|अमीर बन)/g },
  { name: "हमारी सलाह", re: /(हमारी सलाह|हम सलाह देते|सिफ़ारिश|सिफारिश)/g },
  { name: "टिप", re: /टिप/g, allow: negatedAfter },
  {
    name: "hinglish",
    re: /\b(kharid(o|e|iye|ein)?|bech(o|e|iye|ein)?|pakka (profit|munafa|return)|sure ?shot|guarantee|paisa double|le lo|nikal jao)\b/gi,
  },
];

/**
 * The fixed disclosures (guardrails.md §3): the long footer line says "does not guarantee future returns".
 * Listed by key so the allowance cannot drift onto other strings.
 */
const ALLOWED: string[] = ["en:guard.footer", "hi:guard.footer"];

/** Every banned phrase in `text`, as "<rule>: <match>". */
function bannedIn(text: string): string[] {
  const norm = text.normalize("NFKC");
  const hits: string[] = [];
  for (const b of BANNED) {
    for (const m of norm.matchAll(b.re)) {
      if (!b.allow?.(norm, m.index)) hits.push(`${b.name}: ${m[0]}`);
    }
  }
  return hits;
}

/** Walk any value and yield every string with a dotted path ("labels.TRUST_LABELS.rejected.label.hi"). */
function* strings(value: unknown, path: string): Generator<[string, string]> {
  if (typeof value === "string") yield [path, value];
  else if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value)) yield* strings(v, `${path}.${k}`);
  }
}

function allUiStrings(): [string, string][] {
  const out: [string, string][] = [];
  for (const [k, v] of Object.entries(en)) out.push([`en:${k}`, v]);
  for (const [k, v] of Object.entries(hi)) out.push([`hi:${k}`, v]);
  for (const [area, dict] of Object.entries(NAMESPACES)) {
    for (const [k, v] of Object.entries(dict.en)) out.push([`en:${area}.${k}`, v]);
    for (const [k, v] of Object.entries(dict.hi)) out.push([`hi:${area}.${k}`, v]);
  }
  out.push(...strings(labels, "labels"));
  return out;
}

describe("guardrail copy audit", () => {
  it("finds no advice words in any EN or HI UI string", () => {
    const hits = allUiStrings()
      .filter(([key]) => !ALLOWED.includes(key))
      .flatMap(([key, text]) => bannedIn(text).map((h) => `${key} → ${h}`));
    expect(hits).toEqual([]);
  });

  it("scans the shell, every namespace and the kit labels", () => {
    const keys = allUiStrings().map(([k]) => k);
    expect(keys).toContain("en:nav.home");
    expect(keys).toContain("hi:onboarding.promiseTitle");
    expect(keys.some((k) => k.startsWith("labels.TRUST_LABELS."))).toBe(true);
    for (const allowed of ALLOWED) expect(keys).toContain(allowed);
  });

  it("allows the footer disclosure only by key: its negated 'guarantee' would otherwise be caught", () => {
    expect(bannedIn(en["guard.footer"])).not.toEqual([]);
    expect(bannedIn(hi["guard.footer"])).not.toEqual([]);
  });

  it.each([
    "Buy TCS now",
    "Time to sell.",
    "HOLD this one",
    "You should add more",
    "Returns are guaranteed",
    "a sure-shot pick",
    "Our top pick this week",
    "Here is a hot tip",
    "TCS will rise next week",
    "Protect your money",
    "अभी खरीदें",
    "इसे बेच दें",
    "आपको यह शेयर लेना चाहिए",
    "100% गारंटी",
    "यह टिप है",
    "abhi kharido",
  ])("catches %j", (text) => {
    expect(bannedIn(text)).not.toEqual([]);
  });

  it.each([
    "We teach, we don’t tip.",
    "This is not a tip.",
    "हम सिखाते हैं, टिप नहीं देते।",
    "Paper trades only: add or trim a practice holding.",
    "Holdings",
    "Education, not investment advice.",
  ])("allows %j", (text) => {
    expect(bannedIn(text)).toEqual([]);
  });
});
