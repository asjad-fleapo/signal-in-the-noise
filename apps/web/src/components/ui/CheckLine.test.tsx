import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { CheckState } from "@/i18n/labels";
import type { Lang } from "@/types";
import CheckLine from "./CheckLine";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const CASES: [CheckState, string | null, string, string][] = [
  ["ok", "i-check", "done", "हो गया"],
  ["fail", "i-x", "failed", "नहीं हुआ"],
  ["warn", "i-warn", "warning", "चेतावनी"],
  ["pending", null, "waiting", "बाक़ी है"],
];

describe("CheckLine", () => {
  it.each(CASES)("shows %s with an icon shape and a word", (state, icon, en, hi) => {
    const { container, unmount } = renderIn(<CheckLine state={state}>RBI website</CheckLine>);
    const line = container.querySelector(".chk");
    expect(line).toHaveClass(state);
    expect(line).toHaveTextContent(`RBI website · ${en}`);
    expect(line?.querySelector("use")?.getAttribute("href") ?? null).toBe(icon && `#${icon}`);
    unmount();
    const hiView = renderIn(<CheckLine state={state}>RBI website</CheckLine>, "hi");
    expect(hiView.container).toHaveTextContent(`RBI website · ${hi}`);
  });

  it("shows the detail and keeps the state word for screen readers", () => {
    const { container } = renderIn(
      <CheckLine state="ok" detail="found">
        RBI website
      </CheckLine>,
    );
    expect(container).toHaveTextContent("done: RBI website · found");
    expect(screen.getByText("done:")).toHaveClass("sr-only");
  });
});
