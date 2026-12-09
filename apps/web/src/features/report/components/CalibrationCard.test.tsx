import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import strings from "@/i18n/strings/report";
import { CALIBRATION, renderWith } from "./__fixtures__/report";
import CalibrationCard, { type CalibrationStatus } from "./CalibrationCard";

const S = strings.en;

function renderCard(status: CalibrationStatus, selected: number | null = 62, lang: "en" | "hi" = "en") {
  const onRetry = vi.fn();
  renderWith(
    <CalibrationCard
      status={status}
      calibration={status === "ready" ? CALIBRATION : null}
      selected={selected}
      liveFrom="2027-01-06"
      onRetry={onRetry}
    />,
    lang,
  );
  return onRetry;
}

describe("CalibrationCard", () => {
  it("carries the BACKTEST tag, the range, the Brier tiles, the read-out and the full caveat", () => {
    renderCard("ready");
    expect(screen.getByText("BACKTEST")).toBeInTheDocument();
    expect(screen.getByText(/Jan 2024 – Oct 2026 · 1,480 forecasts/)).toBeInTheDocument();
    expect(screen.getByTestId("brier")).toHaveTextContent("0.259");
    expect(screen.getByTestId("brier-baseline")).toHaveTextContent("0.250");
    expect(screen.getByText("4% worse than a coin flip (lower is better).").tagName).toBe("B");
    expect(screen.getByText(CALIBRATION.caveat.en, { exact: false })).toBeVisible();
  });

  it("draws one dot per bucket with n ≥ 20 and lists the rest in a footnote", () => {
    renderCard("ready");
    expect(screen.getAllByTestId("cal-dot")).toHaveLength(6);
    expect(screen.getByText("Not drawn, fewer than 20 forecasts: 70+ (n=12).")).toBeInTheDocument();
  });

  it("puts the callout on the bucket holding the selected chance, and says so in the image label", () => {
    renderCard("ready", 62);
    const callout = screen.getByTestId("cal-callout");
    expect(callout).toHaveTextContent("said 60–65");
    expect(callout).toHaveTextContent("happened 58 (n=212)");
    const img = screen.getByRole("img", { name: /Backtest calibration chart/ });
    expect(img.getAttribute("aria-label")).toContain("6 dots");
    expect(img.getAttribute("aria-label")).toContain("0.259 against 0.250");
    expect(img.getAttribute("aria-label")).toContain("Said 60 to 65, happened 58 in 100, n 212.");
  });

  it("draws no callout when nothing is selected or the chance falls in a hidden bucket", () => {
    renderCard("ready", null);
    expect(screen.queryByTestId("cal-callout")).not.toBeInTheDocument();
  });

  it("skips the callout for a chance in a bucket too small to draw", () => {
    renderCard("ready", 80);
    expect(screen.queryByTestId("cal-callout")).not.toBeInTheDocument();
    expect(screen.getByRole("img").getAttribute("aria-label")).not.toContain("Said");
  });

  it("has a screen-reader table of every bucket", () => {
    renderCard("ready");
    const table = screen.getByRole("table", { name: S.bucketTable });
    expect(within(table).getAllByRole("row")).toHaveLength(8);
    expect(within(table).getByRole("row", { name: "60–65 58 212" })).toBeInTheDocument();
  });

  it("says 'not run yet' and shows no numbers when the backtest is missing", () => {
    renderCard("missing");
    expect(screen.getByText(S.notRun)).toBeInTheDocument();
    expect(screen.getByText("BACKTEST")).toBeInTheDocument();
    expect(screen.queryByTestId("brier")).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText(/Live score starts 6 Jan 2027/)).toBeInTheDocument();
  });

  it("shows a grey panel while loading", () => {
    renderCard("loading");
    expect(screen.queryByTestId("brier")).not.toBeInTheDocument();
    expect(document.querySelectorAll(".sk").length).toBeGreaterThan(0);
  });

  it("offers Try again after a failure", async () => {
    const onRetry = renderCard("error");
    await userEvent.click(screen.getByRole("button", { name: S.tryAgain }));
    expect(onRetry).toHaveBeenCalled();
  });

  it("prints the Hindi read-out and caveat in Hindi", () => {
    renderCard("ready", 62, "hi");
    expect(screen.getByText("सिक्का उछालने से 4% ख़राब (कम स्कोर अच्छा)।")).toBeInTheDocument();
    expect(screen.getByText(CALIBRATION.caveat.hi, { exact: false })).toBeInTheDocument();
    expect(screen.getByText("कहा 60–65")).toBeInTheDocument();
  });
});
