import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/portfolio";
import type { StressResult } from "@/types";
import { BOOK, NIFTY_10 } from "./__fixtures__/portfolio";
import DeRiskPlan from "./DeRiskPlan";

function renderPlan(result: StressResult, lang: "en" | "hi" = "en", drawdown = 0) {
  localStorage.setItem("dost.lang", lang);
  render(
    <LangProvider>
      <MemoryRouter>
        <DeRiskPlan result={result} portfolio={{ ...BOOK, drawdown_pct: drawdown }} stop={-8} />
      </MemoryRouter>
    </LangProvider>,
  );
}

afterEach(() => {
  localStorage.clear();
});

describe("DeRiskPlan", () => {
  it("hides the after-plan result rather than guessing when the API sends no after_plan_pct", () => {
    renderPlan({ ...NIFTY_10, after_plan_pct: undefined });
    expect(screen.getByText("Reliance")).toBeInTheDocument();
    expect(screen.queryByText(strings.en.afterTitle)).toBeNull();
  });

  it("shows no inside-the-stop pill when the plan would still leave the book past the stop", () => {
    renderPlan(NIFTY_10, "en", -2);
    expect(screen.getByText("−6.9%")).toBeInTheDocument();
    expect(screen.queryByText(strings.en.stateInside)).toBeNull();
  });

  it("says the rule would do nothing for an empty plan, in Hindi without the English plan text", () => {
    renderPlan({ ...NIFTY_10, plan: [], plan_text: "English only" }, "hi");
    expect(screen.getByText(strings.hi.planNothing)).toBeInTheDocument();
    expect(screen.queryByText("English only")).toBeNull();
  });
});
