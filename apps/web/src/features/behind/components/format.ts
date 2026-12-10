/**
 * Number formats for the Behind-the-scenes screen (spec 19 §5, rules 1-4). Pure, so each rule is tested on its own.
 * They live here rather than in `lib/format.ts`, which this screen does not own. Latin digits in both languages.
 */
import type { Lang } from "@/types";

const nfIN = new Intl.NumberFormat("en-IN");
const MILLION = 1_000_000;
const PLAIN_TOKENS_BELOW = 10_000;
const SECONDS_PER_MIN = 60;
const DECIMALS_UP_TO_S = 10;
/** Below this a stage would round to "0 s", which reads as "did not run". */
const TINY_S = 0.05;
const PAISE_BELOW_INR = 10;
const IST_OFFSET_MIN = 330;
const MS_PER_MIN = 60_000;

/** Rule 2: "3.1M" at or above a million, "0.42M" below it, a plain "8,400" under 10,000. */
export function fmtTokens(n: number): string {
  if (n < PLAIN_TOKENS_BELOW) return nfIN.format(Math.round(n));
  const m = n / MILLION;
  return `${m >= 1 ? m.toFixed(1) : m.toFixed(2)}M`;
}

/** Rule 3: "38 s", "4.2 s" (one decimal only up to 10 s), "6 min 40 s"; Hindi "6 मि 40 से". */
export function fmtDuration(seconds: number, lang: Lang = "en"): string {
  const [min, sec] = lang === "hi" ? ["मि", "से"] : ["min", "s"];
  if (seconds > 0 && seconds < TINY_S) return `< 0.1 ${sec}`;
  if (Math.round(seconds) < SECONDS_PER_MIN) {
    const shown = seconds > 0 && seconds < DECIMALS_UP_TO_S ? seconds.toFixed(1) : String(Math.round(seconds));
    return `${shown.replace(/\.0$/, "")} ${sec}`;
  }
  const whole = Math.round(seconds);
  const m = Math.floor(whole / SECONDS_PER_MIN);
  const s = whole % SECONDS_PER_MIN;
  return s === 0 ? `${String(m)} ${min}` : `${String(m)} ${min} ${String(s)} ${sec}`;
}

/** Rule 4: "₹0", "₹9.40" (two decimals under ₹10), "₹186", "₹1,240". */
export function fmtInr(n: number): string {
  if (n === 0) return "₹0";
  if (n < PAISE_BELOW_INR) return `₹${n.toFixed(2)}`;
  return `₹${nfIN.format(Math.round(n))}`;
}

/** "$2.19": the API's own USD figure, two decimals. */
export function fmtUsd(n: number): string {
  return `$${n.toFixed(2)}`;
}

/** Rule 1: cost per stock = cost ÷ stocks, or null when there are no stocks (shown as "n/a"). */
export function perStock(inr: number, stocks: number): number | null {
  return stocks > 0 ? inr / stocks : null;
}

/** "15:23:20": the IST wall-clock time of an ISO timestamp, whatever the browser's zone. */
export function istClock(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  const ist = new Date(d.getTime() + (IST_OFFSET_MIN + d.getTimezoneOffset()) * MS_PER_MIN);
  return [ist.getHours(), ist.getMinutes(), ist.getSeconds()].map((v) => String(v).padStart(2, "0")).join(":");
}

/** "15:23": hours and minutes of `istClock`. */
export function istHm(iso: string): string {
  return istClock(iso).slice(0, 5);
}
