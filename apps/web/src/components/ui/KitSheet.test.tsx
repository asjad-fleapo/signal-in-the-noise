import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import KitSheet from "./KitSheet";

function renderKit(lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <KitSheet />
      <div id="overlay" />
    </LangProvider>,
  );
}

const BANNED = /buy|sell|guaranteed/i;

describe("KitSheet", () => {
  it("shows every kit component", () => {
    const { container } = renderKit();
    expect(screen.getByRole("heading", { level: 1, name: "Dost component sheet" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "62 of 100 dots filled" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "54 of 100 dots filled, was 62" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "49 of 100 dots filled, was 47" })).toBeInTheDocument();
    expect(container.querySelectorAll(".tb")).toHaveLength(4);
    expect(container.querySelectorAll(".cs")).toHaveLength(4 + 2);
    expect(container.querySelectorAll(".turn")).toHaveLength(4);
    expect(container.querySelectorAll(".meter")).toHaveLength(3);
    expect(container.querySelectorAll(".chk")).toHaveLength(4);
    expect(container.querySelectorAll(".gr")).toHaveLength(3);
    expect(container).toHaveTextContent("BACKTEST");
    expect(container).toHaveTextContent("PAPER");
    for (const name of ["Bull", "Bear", "Skeptic", "Judge"])
      expect(screen.getByRole("img", { name })).toBeInTheDocument();
  });

  it.each(["en", "hi"] as const)("never says buy, sell or guaranteed (%s)", (lang) => {
    const { container } = renderKit(lang);
    expect(container.textContent).not.toMatch(BANNED);
  });

  it("opens a receipt drawer from a chip with Enter and returns focus on Esc", async () => {
    const user = userEvent.setup();
    renderKit();
    const chip = screen.getAllByRole("button", { name: "Receipt S1: Q2 results, p.4" })[0];
    chip.focus();
    await user.keyboard("{Enter}");
    const dialog = screen.getByRole("dialog", { name: "HDFC Bank, Q2 FY27 results" });
    expect(dialog).toHaveTextContent("Receipt · S1");
    expect(dialog.querySelector("mark.hl")).toHaveTextContent("Net interest margin stood at 3.46%.");
    expect(
      screen.getAllByRole("button", { name: /Receipt S1/ }).every((b) => b.getAttribute("aria-expanded") === "true"),
    ).toBe(true);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(chip).toHaveFocus();
  });

  it("opens and closes the bottom sheet and the modal", async () => {
    const user = userEvent.setup();
    renderKit();
    await user.click(screen.getByRole("button", { name: "Open a bottom sheet" }));
    expect(screen.getByRole("dialog", { name: "Before you go on" }).querySelector(".grab")).not.toBeNull();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Open a modal" }));
    const modal = screen.getByRole("dialog", { name: "Before you go on" });
    const closes = within(modal).getAllByRole("button", { name: "Close" });
    await user.click(closes[1]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open a modal" })).toHaveFocus();
  });

  it("reaches every control with Tab in visual order", async () => {
    const user = userEvent.setup();
    renderKit();
    const names: string[] = [];
    for (let i = 0; i < 9; i++) {
      await user.tab();
      names.push(document.activeElement?.getAttribute("aria-label") ?? document.activeElement?.textContent ?? "");
    }
    expect(names).toEqual([
      "Receipt S1: Q2 results, p.4",
      "Receipt S4: Business news, 8 Dec",
      "Receipt S1: Q2 results, p.4",
      "Receipt S4: Business news, 8 Dec",
      "Receipt S7: RBI press release",
      "Receipt S1: Q2 results, p.4",
      "Receipt S4: Business news, 8 Dec",
      "Open a bottom sheet",
      "Open a modal",
    ]);
  });

  it("switches its own words to Hindi", () => {
    renderKit("hi");
    expect(screen.getByRole("heading", { level: 1, name: "दोस्त कंपोनेंट शीट" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "मॉडल खोलें" })).toBeInTheDocument();
    expect(screen.getByText("सबसे बड़ा एक शेयर")).toBeInTheDocument();
  });
});
