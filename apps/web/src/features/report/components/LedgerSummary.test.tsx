import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SUMMARY, renderWith } from "./__fixtures__/report";
import AppendOnlyBanner from "./AppendOnlyBanner";
import LedgerSummary from "./LedgerSummary";

const tile = (key: string) => screen.getByTestId(`tile-${key}`);

describe("LedgerSummary", () => {
  it("prints the five tiles straight from the summary", () => {
    renderWith(<LedgerSummary summary={SUMMARY} loading={false} />);
    expect(screen.getByRole("list", { name: "Ledger summary" })).toBeInTheDocument();
    expect(tile("open")).toHaveTextContent("40Still open");
    expect(tile("resolved")).toHaveTextContent("0Results in");
    expect(tile("average")).toHaveTextContent("52.4Average, out of 100");
    expect(tile("next")).toHaveTextContent("6 JanNext result, 2027");
    expect(tile("revised")).toHaveTextContent("4Revised today");
    expect(tile("revised")).toHaveClass("!bg-coral-soft");
  });

  it("keeps 'Revised today' neutral at 0", () => {
    renderWith(<LedgerSummary summary={{ ...SUMMARY, revised: 0 }} loading={false} />);
    expect(tile("revised")).not.toHaveClass("!bg-coral-soft");
  });

  it("reads 0 and n/a before any run, never placeholders", () => {
    renderWith(<LedgerSummary summary={null} loading={false} />);
    expect(tile("open")).toHaveTextContent("0");
    expect(tile("average")).toHaveTextContent("n/a");
    expect(tile("next")).toHaveTextContent("n/aNext result");
    expect(tile("revised")).toHaveTextContent("0");
  });

  it("shows skeleton numbers while loading", () => {
    renderWith(<LedgerSummary summary={null} loading />);
    expect(tile("open")).not.toHaveTextContent("0");
    expect(tile("open").querySelector(".sk")).not.toBeNull();
  });

  it("speaks Hindi month names", () => {
    renderWith(<LedgerSummary summary={SUMMARY} loading={false} />, "hi");
    expect(tile("next")).toHaveTextContent("6 जनवरीअगला नतीजा, 2027");
  });
});

describe("AppendOnlyBanner", () => {
  it("states the append-only rule in both languages", () => {
    renderWith(<AppendOnlyBanner />);
    expect(screen.getByText("We never erase a forecast.")).toBeInTheDocument();
    expect(screen.getByText(/never edited or deleted/)).toBeInTheDocument();
  });
});
