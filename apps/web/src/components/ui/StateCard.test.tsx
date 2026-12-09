import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import StateCard, { type StateCardProps } from "./StateCard";

const renderCard = (props: StateCardProps) =>
  render(
    <LangProvider>
      <StateCard {...props} />
    </LangProvider>,
  );

describe("StateCard", () => {
  it.each([
    ["error", "alert"],
    ["offline", "alert"],
    ["stale", "status"],
    ["closed", "status"],
  ] as const)("gives %s the %s role", (kind, role) => {
    renderCard({ kind, title: "Title", size: "banner" });
    expect(screen.getByRole(role)).toHaveTextContent("Title");
  });

  it("renders the title as a heading and a real primary button", async () => {
    const onClick = vi.fn();
    renderCard({ kind: "empty", title: "No research yet.", body: "Detail.", action: { label: "Start", onClick } });
    expect(screen.getByRole("heading", { name: "No research yet." })).toBeInTheDocument();
    expect(screen.getByText("Detail.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("marks loading busy with a labelled progress bar and the now line", () => {
    const { container } = renderCard({
      kind: "loading",
      title: "The team is reading… 12 of 40",
      progress: { done: 12, total: 40, now: "Now: Reliance · Bear is writing" },
    });
    expect(container.querySelector("section")).toHaveAttribute("aria-busy", "true");
    const bar = screen.getByRole("progressbar", { name: "12 of 40 stocks done" });
    expect(bar).toHaveAttribute("aria-valuenow", "12");
    expect(bar).toHaveAttribute("aria-valuemax", "40");
    expect(screen.getByText("Now: Reliance · Bear is writing")).toBeInTheDocument();
  });

  it("draws an empty progress bar when the total is zero", () => {
    const { container } = renderCard({ kind: "loading", title: "t", progress: { done: 0, total: 0 } });
    expect(container.querySelector(".meter > span")).toHaveStyle({ width: "0%" });
  });

  it("shows the error code and both buttons, and moves focus to the primary one", () => {
    renderCard({
      kind: "error",
      title: "We couldn’t finish ITC.",
      code: "llm_timeout",
      action: { label: "Retry ITC", onClick: vi.fn(), icon: "refresh" },
      secondary: { label: "See the 39", onClick: vi.fn() },
    });
    expect(screen.getByText("Code: llm_timeout")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry ITC" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "See the 39" })).toBeInTheDocument();
  });

  it("does not move focus for banners or when told not to", () => {
    renderCard({ kind: "offline", title: "t", size: "banner", action: { label: "Try again", onClick: vi.fn() } });
    expect(screen.getByRole("button", { name: "Try again" })).not.toHaveFocus();
  });

  it("shows what still works, what is paused and a silent countdown when offline", () => {
    renderCard({
      kind: "offline",
      title: "We can’t reach the research desk right now.",
      works: "Still works",
      paused: "Paused",
      action: { label: "Try again", onClick: vi.fn() },
      retryInSeconds: 8,
      focusOnMount: false,
    });
    expect(screen.getByText("Still works")).toBeInTheDocument();
    expect(screen.getByText("Paused")).toBeInTheDocument();
    expect(screen.getByText("Trying by itself in 8 s")).toHaveAttribute("aria-live", "off");
  });

  it("disables a busy button", () => {
    renderCard({ kind: "error", title: "t", size: "inline", action: { label: "Retry", onClick: vi.fn(), busy: true } });
    const button = screen.getByRole("button", { name: "Retry" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
  });

  it("renders children inside the card", () => {
    renderCard({ kind: "stale", title: "Prices are old", children: <p>sample row</p> });
    expect(screen.getByRole("status")).toHaveTextContent("sample row");
  });
});
