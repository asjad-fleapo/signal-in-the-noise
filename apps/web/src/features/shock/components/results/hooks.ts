/** Small behaviours shared by the result frames: single-key shortcuts and the one-time count-up. */
import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { COUNT_MS } from "./resultModel";

/** Typing in a field, or holding a modifier, never triggers a shortcut. */
function isTyping(e: KeyboardEvent): boolean {
  if (e.metaKey || e.ctrlKey || e.altKey) return true;
  const el = e.target;
  return (
    el instanceof HTMLElement &&
    (el.isContentEditable || el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT")
  );
}

/**
 * Single-letter shortcuts on the result frames (`R` report card, `N` try another, `C` copy the reply).
 * Keys are matched case-insensitively; the latest handlers are always used.
 */
export function useResultKeys(keys: Readonly<Record<string, () => void>>): void {
  const ref = useRef(keys);
  useEffect(() => {
    ref.current = keys;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e)) return;
      const key = e.key.toLowerCase();
      if (!Object.hasOwn(ref.current, key)) return;
      e.preventDefault();
      ref.current[key]();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);
}

/**
 * Counts from `from` to `to` once over `COUNT_MS` when `run` is true; otherwise returns `to` at once
 * (direct open, reload, reduced motion). Integers only, as every chance on screen.
 */
export function useCountUp(from: number, to: number, run: boolean): number {
  const [value, setValue] = useState(run ? from : to);
  useEffect(() => {
    if (!run) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const k = Math.min(1, (now - start) / COUNT_MS);
      setValue(Math.round(from + (to - from) * k));
      if (k < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [from, to, run]);
  return run ? value : to;
}

/** Gap kept between the grid and the bottom of `<main>`, so the last card never touches the footer. */
const FILL_GAP_PX = 4;

/**
 * Height in px from the top of `ref` to the bottom of the enclosing `<main>` (minus its padding), kept up to
 * date on resize, so the three columns use exactly the space left and nothing scrolls. Null until measured.
 */
export function useFillHeight(ref: RefObject<HTMLElement | null>): number | null {
  const [height, setHeight] = useState<number | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    const main = el?.closest("main");
    if (!el || !main) return;
    const measure = () => {
      const pad = parseFloat(getComputedStyle(main).paddingBottom) || 0;
      const h = main.getBoundingClientRect().bottom - pad - el.getBoundingClientRect().top - FILL_GAP_PX;
      setHeight(h > 0 ? Math.floor(h) : null);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(main);
    return () => {
      ro.disconnect();
    };
  }, [ref]);
  return height;
}
