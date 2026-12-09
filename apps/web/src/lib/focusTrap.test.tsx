import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { focusableIn, overlayRoot, useFocusTrap, wrapTab } from "./focusTrap";

function Trap({ active, onEscape, name }: { active: boolean; onEscape: () => void; name: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useFocusTrap(ref, active, onEscape);
  return (
    <div ref={ref} tabIndex={-1} data-testid={name}>
      <button type="button">{name} first</button>
      <button type="button">{name} last</button>
    </div>
  );
}

/** The element with `id`; fails the test when it is missing. */
function byId(id: string): HTMLElement {
  const el = document.getElementById(id);
  if (!el) throw new Error(`#${id} missing`);
  return el;
}

const key = (k: string, shiftKey = false) => ({ key: k, shiftKey, preventDefault: vi.fn() });

describe("focusableIn", () => {
  it("lists what Tab can reach, skipping disabled, hidden and tabindex=-1 elements", () => {
    document.body.innerHTML = `<div id="r">
      <button>a</button><button disabled>b</button><a href="#x">c</a><a>no href</a>
      <input type="hidden"><input><span tabindex="0">d</span><span tabindex="-1">e</span>
      <button aria-hidden="true" tabindex="-1">scrim</button><textarea></textarea><select></select></div>`;
    const root = byId("r");
    expect(focusableIn(root).map((el) => el.tagName)).toEqual(["BUTTON", "A", "INPUT", "SPAN", "TEXTAREA", "SELECT"]);
  });
});

describe("wrapTab", () => {
  it("ignores keys other than Tab", () => {
    document.body.innerHTML = `<div id="r"><button>a</button></div>`;
    const e = key("Enter");
    expect(wrapTab(e, byId("r"))).toBe(false);
    expect(e.preventDefault).not.toHaveBeenCalled();
  });

  it("holds focus still when nothing inside can take it", () => {
    document.body.innerHTML = `<div id="r"><p>text</p></div>`;
    const e = key("Tab");
    expect(wrapTab(e, byId("r"))).toBe(true);
    expect(e.preventDefault).toHaveBeenCalled();
  });

  it("pulls focus back in from outside and lets Tab move normally in the middle", () => {
    document.body.innerHTML = `<button id="out">out</button><div id="r"><button>a</button><button>b</button><button>c</button></div>`;
    const root = byId("r");
    const [a, b, c] = focusableIn(root);
    document.getElementById("out")?.focus();
    expect(wrapTab(key("Tab"), root)).toBe(true);
    expect(a).toHaveFocus();
    document.getElementById("out")?.focus();
    expect(wrapTab(key("Tab", true), root)).toBe(true);
    expect(c).toHaveFocus();
    b.focus();
    expect(wrapTab(key("Tab"), root)).toBe(false);
    expect(wrapTab(key("Tab", true), root)).toBe(false);
  });
});

describe("useFocusTrap", () => {
  it("lets only the innermost open trap react to Esc", async () => {
    const outer = vi.fn();
    const inner = vi.fn();
    render(
      <>
        <Trap active onEscape={outer} name="outer" />
        <Trap active onEscape={inner} name="inner" />
      </>,
    );
    expect(screen.getByRole("button", { name: "inner first" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(inner).toHaveBeenCalledTimes(1);
    expect(outer).not.toHaveBeenCalled();
  });

  it("focuses the container when it has nothing focusable, and does nothing while inactive", () => {
    function Empty({ active }: { active: boolean }) {
      const ref = useRef<HTMLDivElement>(null);
      useFocusTrap(ref, active, vi.fn());
      return <div ref={ref} tabIndex={-1} data-testid="empty" />;
    }
    const { rerender } = render(<Empty active={false} />);
    expect(screen.getByTestId("empty")).not.toHaveFocus();
    rerender(<Empty active />);
    expect(screen.getByTestId("empty")).toHaveFocus();
  });
});

describe("overlayRoot", () => {
  it("prefers the shell's #overlay and falls back to <body>", () => {
    document.body.innerHTML = "";
    expect(overlayRoot()).toBe(document.body);
    const overlay = document.createElement("div");
    overlay.id = "overlay";
    document.body.append(overlay);
    expect(overlayRoot()).toBe(overlay);
  });
});
