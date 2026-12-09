// Single source for trust + support labels (spec 00, Logic 1).
import type { Lang, Support, Trust } from "../types";

export const TRUST_LABELS: Record<Trust, { icon: string; tone: string; label: Record<Lang, string> }> = {
  verified: { icon: "i-check", tone: "tb-ok", label: { en: "Checked & true", hi: "जाँचा, सही है" } },
  unverified: { icon: "i-hourglass", tone: "tb-wait", label: { en: "Not confirmed yet", hi: "अभी पक्का नहीं" } },
  rejected: { icon: "i-x", tone: "tb-fake", label: { en: "Fake or hype", hi: "झूठ या हवा" } },
  injection: { icon: "i-warn", tone: "tb-trick", label: { en: "Trick hidden in document", hi: "दस्तावेज़ में छिपी चाल" } },
};

export const SUPPORT_LABELS: Record<Support, { tone: string; label: Record<Lang, string> }> = {
  supported: { tone: "cs-ok", label: { en: "✓ Checked", hi: "✓ जाँचा" } },
  reworded: { tone: "cs-re", label: { en: "↻ Reworded", hi: "↻ शब्द बदले" } },
  opinion: { tone: "cs-op", label: { en: "💭 Opinion", hi: "💭 राय" } },
  cut: { tone: "cs-cut", label: { en: "✂ Cut, no source", hi: "✂ हटाया, स्रोत नहीं" } },
};
