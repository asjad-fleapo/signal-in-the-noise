import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import GuardrailFooter from "@/components/shell/GuardrailFooter";
import { LangProvider } from "@/i18n";
import Modal from "./Modal";

function Page() {
  const [open, setOpen] = useState(false);
  return (
    <LangProvider>
      <div className="app">
        <button type="button" onClick={() => setOpen(true)}>
          Open
        </button>
        <GuardrailFooter />
      </div>
      <div id="overlay" />
      <Modal open={open} onClose={() => setOpen(false)} title="Before you go on">
        <button type="button" onClick={() => setOpen(false)}>
          Got it
        </button>
      </Modal>
    </LangProvider>
  );
}

async function openModal() {
  const user = userEvent.setup();
  render(<Page />);
  const opener = screen.getByRole("button", { name: "Open" });
  await user.tab();
  await user.keyboard("{Enter}");
  return { user, opener, dialog: screen.getByRole("dialog", { name: "Before you go on" }) };
}

describe("Modal", () => {
  it("is a labelled modal dialog in #overlay with focus on its first control", async () => {
    const { dialog } = await openModal();
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(document.getElementById("overlay")).toContainElement(dialog);
    expect(within(dialog).getByRole("button", { name: "Close" })).toHaveFocus();
  });

  it("traps focus with Tab and Shift+Tab", async () => {
    const { user, dialog } = await openModal();
    const close = within(dialog).getByRole("button", { name: "Close" });
    const ok = within(dialog).getByRole("button", { name: "Got it" });
    await user.tab();
    expect(ok).toHaveFocus();
    await user.tab();
    expect(close).toHaveFocus();
    await user.tab({ shift: true });
    expect(ok).toHaveFocus();
  });

  it("closes on Esc, close button, scrim or its own action, returning focus to the opener", async () => {
    const { user, opener } = await openModal();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();

    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(opener).toHaveFocus();

    await user.keyboard("{Enter}");
    const scrim = document.querySelector<HTMLElement>(".scrim");
    if (scrim) await user.click(scrim);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(opener);
    await user.click(screen.getByRole("button", { name: "Got it" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("leaves the guardrail footer visible", async () => {
    const { dialog } = await openModal();
    expect(screen.getByRole("contentinfo")).toBeVisible();
    expect(dialog.parentElement).toHaveClass("bottom-(--spacing-foot)");
  });
});
