import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/explain";
import StockPicker, { type PickerOption } from "./StockPicker";

const OPTIONS: PickerOption[] = [
  { ticker: "HDFCBANK", name: "HDFC Bank", p_yes: 62 },
  { ticker: "TCS", name: "TCS", p_yes: 47 },
];
const ALL: PickerOption[] = [...OPTIONS, { ticker: "INFY", name: "Infosys", p_yes: 52 }];

function renderPicker(options = OPTIONS, all = ALL) {
  const onPick = vi.fn();
  render(
    <LangProvider>
      <StockPicker current="HDFCBANK" options={options} all={all} onPick={onPick} />
    </LangProvider>,
  );
  return onPick;
}

describe("StockPicker", () => {
  it("presses the current stock and shows each chance", () => {
    renderPicker();
    expect(screen.getByRole("group", { name: strings.en.pickerLabel })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "HDFC Bank 62" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "TCS 47" })).toHaveAttribute("aria-pressed", "false");
  });

  it("picks another stock, but not the current one again", async () => {
    const onPick = renderPicker();
    await userEvent.click(screen.getByRole("button", { name: "HDFC Bank 62" }));
    expect(onPick).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "TCS 47" }));
    expect(onPick).toHaveBeenCalledWith("TCS");
  });

  it("offers every stock in the 'All' list", async () => {
    const onPick = renderPicker();
    const list = screen.getByRole("combobox", { name: "All 3 stocks: pick one to explain" });
    await userEvent.selectOptions(list, "INFY");
    expect(onPick).toHaveBeenCalledWith("INFY");
  });

  it("hides the 'All' list when the pills already show every stock, and the chance when unknown", () => {
    renderPicker([{ ticker: "HDFCBANK", name: "HDFC Bank", p_yes: null }], []);
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByRole("button", { name: "HDFC Bank" })).toBeInTheDocument();
  });
});
