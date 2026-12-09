import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import ReceiptChip from "./ReceiptChip";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

describe("ReceiptChip", () => {
  it("is a button named by its receipt id and what it shows", () => {
    renderIn(<ReceiptChip label="S1" chip="Q2 results, p.4" onOpen={vi.fn()} />);
    const chip = screen.getByRole("button", { name: "Receipt S1: Q2 results, p.4" });
    expect(chip).toHaveTextContent("Q2 results, p.4");
    expect(chip).not.toHaveTextContent("S1");
    expect(chip).toHaveAttribute("aria-expanded", "false");
    expect(chip).toHaveAttribute("aria-haspopup", "dialog");
    expect(chip).toHaveClass("rc");
  });

  it("is reached with Tab and opens with Enter or Space", async () => {
    const onOpen = vi.fn();
    renderIn(<ReceiptChip label="S1" chip="Q2 results, p.4" onOpen={onOpen} />);
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByRole("button")).toHaveFocus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");
    expect(onOpen).toHaveBeenCalledTimes(2);
    expect(onOpen).toHaveBeenCalledWith("S1");
  });

  it("opens on click", async () => {
    const onOpen = vi.fn();
    renderIn(<ReceiptChip label="S4" chip="Business news" onOpen={onOpen} />);
    await userEvent.click(screen.getByRole("button"));
    expect(onOpen).toHaveBeenCalledWith("S4");
  });

  it("marks large, open and new chips", () => {
    renderIn(<ReceiptChip label="S7" chip="RBI press release" size="lg" active isNew onOpen={vi.fn()} />);
    const chip = screen.getByRole("button");
    expect(chip).toHaveClass("rc", "lg", "on", "new");
    expect(chip).toHaveAttribute("aria-expanded", "true");
  });

  it("names the chip in Hindi", () => {
    renderIn(<ReceiptChip label="S1" chip="Q2 results, p.4" onOpen={vi.fn()} />, "hi");
    expect(screen.getByRole("button", { name: "रसीद S1: Q2 results, p.4" })).toBeInTheDocument();
  });
});
