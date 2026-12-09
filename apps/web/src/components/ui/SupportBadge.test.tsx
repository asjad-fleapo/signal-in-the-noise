import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang, Support } from "@/types";
import SupportBadge from "./SupportBadge";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const CASES: [Support, string, string, string, string][] = [
  ["supported", "cs-ok", "✓", "Checked", "जाँचा"],
  ["reworded", "cs-re", "↻", "Reworded", "शब्द बदले"],
  ["opinion", "cs-op", "💭", "Opinion", "राय"],
  ["cut", "cs-cut", "✂", "Cut, no source", "हटाया, स्रोत नहीं"],
];

describe("SupportBadge", () => {
  it.each(CASES)("shows %s with its glyph and words in English and Hindi", (support, tone, glyph, en, hi) => {
    const { container, unmount } = renderIn(<SupportBadge support={support} />);
    const badge = container.querySelector(".cs");
    expect(badge).toHaveClass(tone);
    expect(badge).toHaveTextContent(`${glyph}${en}`);
    expect(badge?.querySelector("[aria-hidden='true']")).toHaveTextContent(glyph);
    unmount();
    const hiView = renderIn(<SupportBadge support={support} />, "hi");
    expect(hiView.container.querySelector(".cs")).toHaveTextContent(`${glyph}${hi}`);
  });
});
