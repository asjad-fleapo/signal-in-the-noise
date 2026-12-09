import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import GuardrailFooter from "@/components/shell/GuardrailFooter";
import { LangProvider } from "@/i18n";
import ReceiptChip from "./ReceiptChip";
import Sheet from "./Sheet";

/** A chip that opens a receipt drawer, inside a shell-like page with the footer and #overlay. */
function Page({ side }: { side?: "right" | "bottom" }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <LangProvider>
      <div className="app">
        <ReceiptChip label="S1" chip="Q2 results, p.4" active={open === "S1"} onOpen={setOpen} />
        <GuardrailFooter />
      </div>
      <div id="overlay" />
      <Sheet
        open={open !== null}
        onClose={() => setOpen(null)}
        title="HDFC Bank results"
        kicker="Receipt · S1"
        side={side}
      >
        <a href="#passage">Open the source</a>
      </Sheet>
    </LangProvider>
  );
}

async function openSheet(side?: "right" | "bottom") {
  const user = userEvent.setup();
  render(<Page side={side} />);
  await user.tab();
  const chip = screen.getByRole("button", { name: "Receipt S1: Q2 results, p.4" });
  expect(chip).toHaveFocus();
  await user.keyboard("{Enter}");
  return { user, chip, dialog: screen.getByRole("dialog", { name: "HDFC Bank results" }) };
}

describe("Sheet", () => {
  it("opens from a chip with Enter as a labelled modal dialog in #overlay", async () => {
    const { chip, dialog } = await openSheet();
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(document.getElementById("overlay")).toContainElement(dialog);
    expect(dialog).toHaveTextContent("Receipt · S1");
    expect(dialog).toHaveClass("w-[480px]");
    expect(chip).toHaveAttribute("aria-expanded", "true");
    expect(within(dialog).getByRole("button", { name: "Close" })).toHaveFocus();
  });

  it("traps Tab and Shift+Tab inside the dialog", async () => {
    const { user, dialog } = await openSheet();
    const close = within(dialog).getByRole("button", { name: "Close" });
    const link = within(dialog).getByRole("link", { name: "Open the source" });
    await user.tab();
    expect(link).toHaveFocus();
    await user.tab();
    expect(close).toHaveFocus();
    await user.tab({ shift: true });
    expect(link).toHaveFocus();
  });

  it("closes on Esc and gives focus back to the chip", async () => {
    const { user, chip } = await openSheet();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(chip).toHaveFocus();
    expect(chip).toHaveAttribute("aria-expanded", "false");
  });

  it("closes on the close button and on the scrim", async () => {
    const { user, chip, dialog } = await openSheet();
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(chip).toHaveFocus();
    await user.keyboard("{Enter}");
    const scrim = document.querySelector<HTMLElement>(".scrim");
    expect(scrim).toHaveAttribute("aria-hidden", "true");
    expect(scrim).toHaveAttribute("tabindex", "-1");
    if (scrim) await user.click(scrim);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps the guardrail footer visible above the scrim", async () => {
    const { dialog } = await openSheet();
    const footer = screen.getByRole("contentinfo");
    expect(footer).toBeVisible();
    expect(footer).not.toHaveAttribute("aria-hidden");
    expect(dialog.parentElement).not.toContainElement(footer);
    expect(dialog.parentElement).toHaveClass("bottom-(--spacing-foot)");
  });

  it("renders a bottom sheet with a grab handle", async () => {
    const { dialog } = await openSheet("bottom");
    expect(dialog).toHaveClass("rounded-t-(--radius-sheet)");
    expect(dialog.querySelector(".grab")).toHaveAttribute("aria-hidden", "true");
  });

  it("renders nothing while closed and falls back to <body> outside the shell", () => {
    const onClose = vi.fn();
    const { rerender } = render(
      <LangProvider>
        <Sheet open={false} onClose={onClose} title="Hidden">
          <p>body</p>
        </Sheet>
      </LangProvider>,
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    rerender(
      <LangProvider>
        <Sheet open onClose={onClose} title="Shown">
          <p>body</p>
        </Sheet>
      </LangProvider>,
    );
    const dialog = screen.getByRole("dialog", { name: "Shown" });
    expect(dialog.parentElement?.parentElement).toBe(document.body);
    expect(dialog.querySelector(".grab")).toBeNull();
  });

  it("names its close button in Hindi", () => {
    localStorage.setItem("dost.lang", "hi");
    render(
      <LangProvider>
        <Sheet open onClose={vi.fn()} title="रसीद">
          <p>body</p>
        </Sheet>
      </LangProvider>,
    );
    expect(screen.getByRole("button", { name: "बंद करें" })).toBeInTheDocument();
  });
});
