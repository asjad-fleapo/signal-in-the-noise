import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import ChanceCard from "./ChanceCard";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const CALIBRATION = { bucket: "60–65", said_mid: 62, happened_pct: 58, n: 212 };

describe("ChanceCard", () => {
  it("states both chances, computing the opposite as 100 − p", () => {
    const { container } = renderIn(<ChanceCard p={62} />);
    expect(container).toHaveTextContent(/62 in 100 chance to do better than the Nifty 50 \(and 38 in 100 it won’t\)\./);
    expect(screen.getByRole("img", { name: "62 of 100 dots filled" })).toBeInTheDocument();
  });

  it.each([0, 1, 50, 99, 100])("keeps the two chances summing to 100 for p = %i", (p) => {
    const { container } = renderIn(<ChanceCard p={p} />);
    expect(container).toHaveTextContent(`${p} in 100`);
    expect(container).toHaveTextContent(`and ${100 - p} in 100`);
  });

  it("shows the honest range and the backtest calibration with its tag", () => {
    const { container } = renderIn(<ChanceCard p={62} band={[55, 68]} calibration={CALIBRATION} />);
    expect(container).toHaveTextContent("Honest range 55 to 68");
    expect(container).toHaveTextContent("when we said 60–65, it happened 58 times in 100 (n=212)");
    expect(container.querySelector(".bt")).toHaveTextContent("BACKTEST");
  });

  it("says the backtest has not run instead of showing a placeholder", () => {
    const { container, rerender } = renderIn(<ChanceCard p={62} />);
    expect(container).toHaveTextContent("BACKTEST: Backtest figure, not a live track record not run yet");
    rerender(
      <LangProvider>
        <ChanceCard p={62} calibration={{ ...CALIBRATION, n: 0 }} />
      </LangProvider>,
    );
    expect(container).toHaveTextContent("not run yet");
    expect(container).not.toHaveTextContent("Honest range");
  });

  it("always carries the guardrail line", () => {
    const { container } = renderIn(<ChanceCard p={62} />);
    expect(container.querySelector(".gr")).toHaveTextContent("A chance is not a promise.");
  });

  it("states a fall in words and with the ringed dots", () => {
    const { container } = renderIn(<ChanceCard p={54} was={62} />);
    expect(screen.getByText("down 8 from 62")).toHaveClass("sr-only");
    expect(container.querySelectorAll(".dg.lost")).toHaveLength(8);
    expect(container.querySelector(".down")).toHaveTextContent("▼");
  });

  it("states a rise in words", () => {
    const { container } = renderIn(<ChanceCard p={49} was={47} compact />);
    expect(screen.getByText("up 2 from 47")).toBeInTheDocument();
    expect(container.querySelector(".up")).toHaveTextContent("▲");
    expect(container.querySelector(".text-\\[28px\\]")).toBeInTheDocument();
  });

  it("shows no change line when the chance did not move", () => {
    renderIn(<ChanceCard p={50} was={50} />);
    expect(screen.queryByText(/from 50/)).not.toBeInTheDocument();
  });

  it("reads in Hindi with Latin digits", () => {
    const { container } = renderIn(<ChanceCard p={62} band={[55, 68]} calibration={CALIBRATION} />, "hi");
    expect(container).toHaveTextContent("100 में से 62 संभावना कि यह Nifty 50 से बेहतर करे (और 100 में से 38 कि ऐसा न हो)।");
    expect(container).toHaveTextContent("ईमानदार दायरा 55 से 68");
    expect(container.querySelector(".bt")).toHaveTextContent("BACKTEST");
  });
});
