/** Number formats used by the Market Shock screens. */
import { inr, num } from "@/lib/format";

/** "₹5.80" under ₹100 (2 decimals), "₹186" above (spec 11 §4, `cost`). */
export function costInr(n: number): string {
  return n < 100 ? `₹${num(n, 2)}` : inr(n);
}

/** "0:21" */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** A step's time: "0.1 s" under a second (never "0.0"), whole seconds above. */
export function stepSeconds(ms: number): string {
  return ms < 1_000 ? (Math.max(ms, 100) / 1_000).toFixed(1) : String(Math.round(ms / 1_000));
}
