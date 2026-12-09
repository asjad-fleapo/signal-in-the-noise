import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import BacktestTag, { LiveTag, PaperTag } from "./BacktestTag";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

describe("BacktestTag, PaperTag and LiveTag", () => {
  it("show their tag in Latin capitals and explain it to screen readers", () => {
    const { container } = renderIn(
      <>
        <BacktestTag />
        <PaperTag />
        <LiveTag />
      </>,
    );
    expect(container.querySelector(".bt")).toHaveTextContent(/^BACKTEST/);
    expect(screen.getByText(/not a live track record/)).toHaveClass("sr-only");
    const [paper, live] = container.querySelectorAll(".lv");
    expect(paper).toHaveTextContent(/^PAPER: Paper trade, not real money/);
    expect(live).toHaveTextContent(/^LIVE: Measured live/);
  });

  it("stay in Latin capitals in Hindi", () => {
    const { container } = renderIn(
      <>
        <BacktestTag />
        <PaperTag />
      </>,
      "hi",
    );
    expect(container.querySelector(".bt")).toHaveTextContent(/^BACKTEST: बैकटेस्ट/);
    expect(container.querySelector(".lv")).toHaveTextContent(/^PAPER: काग़ज़ी सौदा/);
  });

  it("accept a custom label", () => {
    const { container } = renderIn(<BacktestTag label="BACKTEST 2019–2025" />);
    expect(container.querySelector(".bt")).toHaveTextContent(/^BACKTEST 2019–2025/);
  });
});
