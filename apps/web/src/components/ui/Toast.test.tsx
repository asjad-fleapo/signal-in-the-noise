import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import Toast, { TOAST_MS } from "./Toast";

const renderToast = (props: Parameters<typeof Toast>[0]) =>
  render(
    <LangProvider>
      <button type="button">where focus was</button>
      <Toast {...props} />
    </LangProvider>,
  );

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Toast", () => {
  it("speaks politely, never takes focus and hides itself after 4 s", () => {
    const onDismiss = vi.fn();
    renderToast({ message: "A run is already going. Showing it.", onDismiss });
    screen.getByRole("button", { name: "where focus was" }).focus();
    const region = screen.getByRole("status");
    expect(region).toHaveAttribute("aria-live", "polite");
    expect(region).toHaveTextContent("A run is already going. Showing it.");
    expect(screen.getByRole("button", { name: "where focus was" })).toHaveFocus();
    act(() => {
      vi.advanceTimersByTime(TOAST_MS - 1);
    });
    expect(onDismiss).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("runs its action, then dismisses", () => {
    const onClick = vi.fn();
    const onDismiss = vi.fn();
    renderToast({
      message: "Could not start the run.",
      tone: "error",
      action: { label: "Try again", onClick },
      onDismiss,
    });
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("can be dismissed by hand", () => {
    const onDismiss = vi.fn();
    renderToast({ message: "m", onDismiss });
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
