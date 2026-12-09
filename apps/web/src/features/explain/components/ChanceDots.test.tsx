import { render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/explain";
import { RESEARCH } from "./__fixtures__/explain";
import ChanceDots from "./ChanceDots";

function renderDots(props: Partial<ComponentProps<typeof ChanceDots>> = {}, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <MemoryRouter>
        <ChanceDots
          pYes={62}
          band={[55, 68]}
          calibration={RESEARCH.calibration_note}
          resolvesOn="2027-01-06"
          {...props}
        />
      </MemoryRouter>
    </LangProvider>,
  );
}

describe("ChanceDots", () => {
  it("fills exactly p_yes dots and states the opposite chance, computed as 100 − p", () => {
    renderDots({ pYes: 71 });
    expect(document.querySelectorAll(".dg.on")).toHaveLength(71);
    expect(screen.getByText("71")).toBeInTheDocument();
    expect(screen.getByText("29")).toBeInTheDocument();
    expect(screen.getByText(/71 in 100 it does better/)).toHaveTextContent(
      "71 in 100 it does better · 29 in 100 it doesn't",
    );
  });

  it("shows the band and the calibration line with the BACKTEST tag linking to the report card", () => {
    renderDots();
    expect(screen.getByText("55 to 68")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /BACKTEST/ })).toHaveAttribute("href", "/report-card");
    expect(
      screen.getByText(
        /When we said 60–65, it happened 58 times in 100 \(n=212\)\. Live forecasts resolve from 6 Jan 2027\./,
      ),
    ).toBeInTheDocument();
  });

  it("hides the band, the BACKTEST line and the date when they are unknown", () => {
    renderDots({ band: null, calibration: null, resolvesOn: null });
    expect(screen.queryByText(strings.en.range)).toBeNull();
    expect(screen.queryByText(/BACKTEST/)).toBeNull();
    renderDots({ resolvesOn: null });
    expect(screen.queryByText(/Live forecasts/)).toBeNull();
  });

  it("rings the dots lost after a shock", () => {
    renderDots({ pYes: 54, was: 62 });
    expect(document.querySelectorAll(".dg.lost")).toHaveLength(8);
  });

  it("speaks Hindi", () => {
    renderDots({}, "hi");
    expect(screen.getByRole("heading", { name: strings.hi.dotsTitle })).toBeInTheDocument();
    expect(screen.getByText("55 से 68")).toBeInTheDocument();
    expect(screen.getByText(/6 जनवरी 2027/)).toBeInTheDocument();
  });
});
