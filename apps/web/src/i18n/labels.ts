// Single source for the UI kit's words in both languages (spec 00, Logic 1 and §7).
// Agent text stays English; these are the labels the kit draws around it.
import type { Agent, Lang, Limit, Support, Trust } from "@/types";

type Words = Record<Lang, string>;

export const TRUST_LABELS: Record<Trust, { icon: string; tone: string; label: Words }> = {
  verified: { icon: "i-check", tone: "tb-ok", label: { en: "Checked & true", hi: "जाँचा, सही है" } },
  unverified: { icon: "i-hourglass", tone: "tb-wait", label: { en: "Not confirmed yet", hi: "अभी पक्का नहीं" } },
  rejected: { icon: "i-x", tone: "tb-fake", label: { en: "Fake or hype", hi: "झूठ या हवा" } },
  injection: { icon: "i-warn", tone: "tb-trick", label: { en: "Trick hidden in document", hi: "दस्तावेज़ में छिपी चाल" } },
};

/** `glyph` is the badge's icon (hidden from screen readers); `label` is the words. */
export const SUPPORT_LABELS: Record<Support, { tone: string; glyph: string; label: Words }> = {
  supported: { tone: "cs-ok", glyph: "✓", label: { en: "Checked", hi: "जाँचा" } },
  reworded: { tone: "cs-re", glyph: "↻", label: { en: "Reworded", hi: "शब्द बदले" } },
  opinion: { tone: "cs-op", glyph: "💭", label: { en: "Opinion", hi: "राय" } },
  cut: { tone: "cs-cut", glyph: "✂", label: { en: "Cut, no source", hi: "हटाया, स्रोत नहीं" } },
};

/** Who each agent is, in plain words (spec 03 §7). Bull "finds the good news", never a trade call. */
export const AGENT_LABELS: Record<Agent, { avatar: string; bubble: string; name: Words; role: Words }> = {
  bull: {
    avatar: "av-bull",
    bubble: "bub-bull",
    name: { en: "Bull", hi: "बुल" },
    role: { en: "finds the good news", hi: "अच्छी ख़बर ढूँढता है" },
  },
  bear: {
    avatar: "av-bear",
    bubble: "bub-bear",
    name: { en: "Bear", hi: "बेयर" },
    role: { en: "finds the risks", hi: "जोखिम ढूँढता है" },
  },
  skeptic: {
    avatar: "av-skep",
    bubble: "bub-skep",
    name: { en: "Skeptic", hi: "स्केप्टिक" },
    role: { en: "checks if it's real", hi: "जाँचता है कि बात सच है या नहीं" },
  },
  judge: {
    avatar: "av-judge",
    bubble: "bub-judge",
    name: { en: "Judge", hi: "जज" },
    role: { en: "weighs it all", hi: "सब तौलता है" },
  },
};

/** Meter state: icon + word + colour, so the state is never colour alone (spec 15 Logic 3). */
export const METER_STATES: Record<Limit["state"], { icon: string; fill: string; text: string; label: Words }> = {
  ok: { icon: "i-check", fill: "bg-bull", text: "text-bull-deep", label: { en: "OK", hi: "ठीक" } },
  near: { icon: "i-tri", fill: "bg-skep", text: "text-skep-deep", label: { en: "Close to limit", hi: "सीमा के पास" } },
  breach: { icon: "i-x", fill: "bg-bear", text: "text-bear-deep", label: { en: "Over the limit", hi: "सीमा से ऊपर" } },
};

export type CheckState = "ok" | "fail" | "warn" | "pending";

/** One line of a check list (`.chk`): the icon shape and the word both carry the state. */
export const CHECK_STATES: Record<CheckState, { icon: string | null; label: Words }> = {
  ok: { icon: "i-check", label: { en: "done", hi: "हो गया" } },
  fail: { icon: "i-x", label: { en: "failed", hi: "नहीं हुआ" } },
  warn: { icon: "i-warn", label: { en: "warning", hi: "चेतावनी" } },
  pending: { icon: null, label: { en: "waiting", hi: "बाक़ी है" } },
};

/** Tags stay in Latin capitals in both languages (issue #6, Accessibility). */
export const TAGS = { backtest: "BACKTEST", paper: "PAPER", live: "LIVE" } as const;

/** Every other word the kit draws. `{name}` placeholders are filled by `fill()`. */
export const KIT_COPY = {
  why: { en: "Why I think this", hi: "मैं ऐसा क्यों सोचता हूँ" },
  receiptAria: { en: "Receipt {label}: {chip}", hi: "रसीद {label}: {chip}" },
  dotsAria: { en: "{p} of 100 dots filled", hi: "100 में से {p} बिंदु भरे" },
  dotsWas: { en: "{p} of 100 dots filled, was {was}", hi: "100 में से {p} बिंदु भरे, पहले {was}" },
  outOf: { en: "out of 100", hi: "100 में से" },
  inHundred: { en: "{n} in 100", hi: "100 में से {n}" },
  chanceLead: { en: "chance to do better than the Nifty 50", hi: "संभावना कि यह Nifty 50 से बेहतर करे" },
  chanceOppPre: { en: "(and ", hi: "(और " },
  chanceOppPost: { en: " it won’t)", hi: " कि ऐसा न हो)" },
  range: { en: "Honest range {lo} to {hi}", hi: "ईमानदार दायरा {lo} से {hi}" },
  calibration: {
    en: "when we said {bucket}, it happened {pct} times in 100 (n={n})",
    hi: "जब हमने {bucket} कहा, तब 100 में से {pct} बार ऐसा हुआ (n={n})",
  },
  calibrationNone: { en: "not run yet", hi: "अभी नहीं चला" },
  changeUp: { en: "up {n} from {was}", hi: "{was} से {n} ऊपर" },
  changeDown: { en: "down {n} from {was}", hi: "{was} से {n} नीचे" },
  close: { en: "Close", hi: "बंद करें" },
  typing: { en: "{name} is writing", hi: "{name} लिख रहा है" },
  wasText: { en: "was “{text}”", hi: "पहले “{text}”" },
  of: { en: "of {limit}", hi: "{limit} में से" },
  paperAria: { en: "Paper trade, not real money", hi: "काग़ज़ी सौदा, असली पैसा नहीं" },
  backtestAria: { en: "Backtest figure, not a live track record", hi: "बैकटेस्ट का आँकड़ा, असली रिकॉर्ड नहीं" },
  liveAria: { en: "Measured live", hi: "असल में मापा गया" },
  fullStop: { en: ".", hi: "।" },
  kitTitle: { en: "Dost component sheet", hi: "दोस्त कंपोनेंट शीट" },
  kitIntro: {
    en: "Every screen is built from these pieces. The values below are samples for this sheet only.",
    hi: "हर स्क्रीन इन्हीं टुकड़ों से बनी है। नीचे के आँकड़े सिर्फ़ इस शीट के नमूने हैं।",
  },
  kitOpenModal: { en: "Open a modal", hi: "मॉडल खोलें" },
  kitOpenBottom: { en: "Open a bottom sheet", hi: "नीचे से शीट खोलें" },
  kitModalTitle: { en: "Before you go on", hi: "आगे बढ़ने से पहले" },
  kitModalBody: {
    en: "This is practice money. Nothing here is a real trade.",
    hi: "यह अभ्यास का पैसा है। यहाँ कोई असली सौदा नहीं होता।",
  },
  kitPosition: { en: "Largest single stock", hi: "सबसे बड़ा एक शेयर" },
  kitSector: { en: "Biggest sector", hi: "सबसे बड़ा सेक्टर" },
  kitDip: { en: "Dip from the highest point", hi: "सबसे ऊँचे स्तर से गिरावट" },
  kitReceiptKicker: { en: "Receipt · {label}", hi: "रसीद · {label}" },
} satisfies Record<string, Words>;

export type KitKey = keyof typeof KIT_COPY;

/** The kit string for `key` in `lang`, with `{name}` placeholders replaced. */
export function kit(key: KitKey, lang: Lang, vars?: Record<string, string | number>): string {
  let s: string = KIT_COPY[key][lang];
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}
