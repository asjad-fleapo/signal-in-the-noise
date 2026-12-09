import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import Kit from "./Kit";

describe("Kit page", () => {
  it("shows the component sheet under the page title", () => {
    render(
      <LangProvider>
        <Kit />
        <div id="overlay" />
      </LangProvider>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Component kit" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "62 of 100 dots filled" })).toBeInTheDocument();
  });

  it("opens a receipt drawer from the keyboard and gives focus back", async () => {
    const user = userEvent.setup();
    render(
      <LangProvider>
        <Kit />
        <div id="overlay" />
      </LangProvider>,
    );
    await user.tab();
    const chip = screen.getAllByRole("button", { name: "Receipt S1: Q2 results, p.4" })[0];
    expect(chip).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(chip).toHaveFocus();
  });
});
