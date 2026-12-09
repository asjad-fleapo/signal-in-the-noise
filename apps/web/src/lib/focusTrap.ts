import { useEffect, useRef, type RefObject } from "react";

/** Focus management shared by Sheet and Modal: keep Tab inside the dialog, close on Esc, return focus. */

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled]):not([type='hidden'])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

/** Elements inside `root` a keyboard user can Tab to, in DOM order. */
export function focusableIn(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => el.getAttribute("aria-hidden") !== "true" && el.tabIndex >= 0,
  );
}

/** On Tab / Shift+Tab at either end of `root`, wrap focus to the other end. Returns true when it moved focus. */
export function wrapTab(e: Pick<KeyboardEvent, "key" | "shiftKey" | "preventDefault">, root: HTMLElement): boolean {
  if (e.key !== "Tab") return false;
  const items = focusableIn(root);
  const first = items.at(0);
  const last = items.at(-1);
  if (!first || !last) {
    e.preventDefault();
    return true;
  }
  const active = document.activeElement;
  const outside = !root.contains(active);
  if (e.shiftKey && (active === first || outside)) {
    e.preventDefault();
    last.focus();
    return true;
  }
  if (!e.shiftKey && (active === last || outside)) {
    e.preventDefault();
    first.focus();
    return true;
  }
  return false;
}

// Open traps, innermost last: only the innermost one reacts to Esc and Tab.
const stack: symbol[] = [];

/**
 * While `active`, moves focus into `ref` (its first focusable element), keeps Tab inside it, calls
 * `onEscape` on Esc, and on deactivate returns focus to whatever had it before (the opener).
 */
export function useFocusTrap(ref: RefObject<HTMLElement | null>, active: boolean, onEscape: () => void): void {
  const escape = useRef(onEscape);
  useEffect(() => {
    escape.current = onEscape;
  });

  useEffect(() => {
    const root = ref.current;
    if (!active || !root) return;
    const id = Symbol("trap");
    stack.push(id);
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    (focusableIn(root).at(0) ?? root).focus();

    const onKey = (e: KeyboardEvent) => {
      if (stack.at(-1) !== id) return;
      if (e.key === "Escape") {
        e.preventDefault();
        escape.current();
        return;
      }
      wrapTab(e, root);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      stack.splice(stack.indexOf(id), 1);
      opener?.focus();
    };
  }, [active, ref]);
}

/** Where dialogs render: the shell's `#overlay` (a sibling of the app grid), or `<body>` outside the shell. */
export function overlayRoot(): HTMLElement {
  return document.getElementById("overlay") ?? document.body;
}
