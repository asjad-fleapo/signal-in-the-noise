import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import AgentAvatar from "./AgentAvatar";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

describe("AgentAvatar", () => {
  it("is decorative by default, since the name is written next to it", () => {
    const { container } = renderIn(<AgentAvatar agent="skeptic" className="av" />);
    const svg = container.querySelector("svg");
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).toHaveAttribute("width", "34");
    expect(svg).toHaveClass("av");
    expect(svg?.querySelector("use")).toHaveAttribute("href", "#av-skep");
  });

  it.each([
    ["bull", "Bull", "बुल"],
    ["bear", "Bear", "बेयर"],
    ["skeptic", "Skeptic", "स्केप्टिक"],
    ["judge", "Judge", "जज"],
  ] as const)("names %s when labelled, in English and Hindi", (agent, en, hi) => {
    const { unmount } = renderIn(<AgentAvatar agent={agent} size={40} labelled />);
    expect(screen.getByRole("img", { name: en })).toHaveAttribute("height", "40");
    unmount();
    renderIn(<AgentAvatar agent={agent} labelled />, "hi");
    expect(screen.getByRole("img", { name: hi })).toBeInTheDocument();
  });
});
