import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import { TRUST_LABELS } from "@/i18n/labels";
import type { Lang, Trust } from "@/types";
import TrustBadge from "./TrustBadge";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const CASES: [Trust, string, string, string][] = [
  ["verified", "i-check", "Checked & true", "जाँचा, सही है"],
  ["unverified", "i-hourglass", "Not confirmed yet", "अभी पक्का नहीं"],
  ["rejected", "i-x", "Fake or hype", "झूठ या हवा"],
  ["injection", "i-warn", "Trick hidden in document", "दस्तावेज़ में छिपी चाल"],
];

describe("TrustBadge", () => {
  it.each(CASES)("shows %s with its icon and words in English and Hindi", (trust, icon, en, hi) => {
    const { container, unmount } = renderIn(<TrustBadge trust={trust} />);
    const badge = container.querySelector(".tb");
    expect(badge).toHaveClass(TRUST_LABELS[trust].tone);
    expect(badge).toHaveTextContent(en);
    expect(badge?.querySelector("use")).toHaveAttribute("href", `#${icon}`);
    expect(badge?.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    unmount();
    renderIn(<TrustBadge trust={trust} />, "hi");
    expect(screen.getByText(hi)).toBeInTheDocument();
  });

  it("keeps the words for screen readers and as a tooltip when short", () => {
    const { container } = renderIn(<TrustBadge trust="rejected" short />);
    expect(screen.getByText("Fake or hype")).toHaveClass("sr-only");
    expect(container.querySelector(".tb")).toHaveAttribute("title", "Fake or hype");
  });
});
