import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import type { Lang } from "@/types";
import GuardrailLine from "./GuardrailLine";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

describe("GuardrailLine", () => {
  it("shows the short line with its first sentence in bold", () => {
    const { container } = renderIn(<GuardrailLine className="mt-2" />);
    const line = container.querySelector("p.gr");
    expect(line).toHaveClass("mt-2");
    expect(line).toHaveTextContent(en["guard.short"]);
    expect(line?.querySelector("b")).toHaveTextContent("We teach, we don't tip.");
    expect(line?.querySelector("use")).toHaveAttribute("href", "#i-cap");
  });

  it("shows the full disclosure", () => {
    const { container } = renderIn(<GuardrailLine variant="full" />);
    expect(container.querySelector("b")).toHaveTextContent(en["guard.footerLead"]);
    expect(container).toHaveTextContent(en["guard.footer"]);
  });

  it("splits the Hindi line at the danda", () => {
    const { container } = renderIn(<GuardrailLine />, "hi");
    expect(container.querySelector("b")).toHaveTextContent("हम सिखाते हैं, टिप नहीं देते।");
    expect(container).toHaveTextContent(hi["guard.short"]);
  });
});
