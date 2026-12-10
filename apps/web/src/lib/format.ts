import type { Lang } from "@/types";

/** Display formatting for money, numbers, chances and IST dates. Latin digits in both languages. */

const MINUS = "−"; // real minus sign
const IST_OFFSET_MIN = 330; // UTC+05:30
const MS_PER_MIN = 60_000;
const SECONDS_PER_MIN = 60;
const nfIN = new Intl.NumberFormat("en-IN");

/** ₹10,01,240 (Indian grouping, Latin digits in both languages). */
export function inr(n: number): string {
  return (n < 0 ? MINUS : "") + "₹" + nfIN.format(Math.round(Math.abs(n)));
}

/** Plain number with Indian grouping and fixed decimals: 26,142.35 */
export function num(n: number, dp = 2): string {
  const s = new Intl.NumberFormat("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp }).format(
    Math.abs(n),
  );
  return (n < 0 ? MINUS : "") + s;
}

/** +0.42% / −0.21% with the real minus sign. */
export function pct(n: number, dp = 1, signed = true): string {
  const s = Math.abs(n).toFixed(dp) + "%";
  if (n < 0) return MINUS + s;
  return (signed && n > 0 ? "+" : "") + s;
}

/** "62 out of 100" / "100 में से 62" */
export function chance(p: number, lang: Lang = "en"): string {
  const v = clampChance(p);
  return lang === "hi" ? `100 में से ${v}` : `${v} out of 100`;
}

/** "62 in 100 it does better, 38 in 100 it doesn't" — the opposite chance is always stated. */
export function opposite(p: number): number {
  return 100 - clampChance(p);
}

export function clampChance(p: number): number {
  if (p < 0 || p > 100 || !Number.isFinite(p)) console.warn(`chance out of range: ${p}`);
  return Math.min(100, Math.max(0, Math.round(p || 0)));
}

const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जन", "फ़र", "मार्च", "अप्रै", "मई", "जून", "जुला", "अग", "सितं", "अक्टू", "नवं", "दिसं"],
};
const MONTHS_LONG_HI = [
  "जनवरी",
  "फ़रवरी",
  "मार्च",
  "अप्रैल",
  "मई",
  "जून",
  "जुलाई",
  "अगस्त",
  "सितंबर",
  "अक्टूबर",
  "नवंबर",
  "दिसंबर",
];

/** Parts of an ISO time as seen in IST, whatever the browser's zone. */
function istParts(iso: string) {
  const d = new Date(iso);
  const ist = new Date(d.getTime() + (IST_OFFSET_MIN + d.getTimezoneOffset()) * MS_PER_MIN);
  return { y: ist.getFullYear(), m: ist.getMonth(), d: ist.getDate(), hh: ist.getHours(), mm: ist.getMinutes() };
}

/** "9 Dec, 15:30 IST" / "9 दिसं, 15:30 IST" */
export function istShort(iso: string, lang: Lang = "en"): string {
  const p = istParts(iso);
  return `${p.d} ${MONTHS[lang][p.m]}, ${String(p.hh).padStart(2, "0")}:${String(p.mm).padStart(2, "0")} IST`;
}

/** "10 Dec" / "10 दिसं" for a calendar date such as "2026-12-10" (no time-zone shift: it is already a date). */
export function dayMonth(isoDate: string, lang: Lang = "en"): string {
  const [, month = "1", day = "1"] = isoDate.split("-");
  return `${String(Number(day))} ${MONTHS[lang][Number(month) - 1] ?? ""}`;
}

/** "9 Dec 2026" / "9 दिसंबर 2026" */
export function dateLong(iso: string, lang: Lang = "en"): string {
  const p = istParts(iso);
  const month = lang === "hi" ? MONTHS_LONG_HI[p.m] : MONTHS.en[p.m];
  return `${p.d} ${month} ${p.y}`;
}

/** "6 min 40 s" / "6 मि 40 से" */
export function duration(seconds: number, lang: Lang = "en"): string {
  const m = Math.floor(seconds / SECONDS_PER_MIN);
  const s = Math.round(seconds % SECONDS_PER_MIN);
  return lang === "hi" ? `${m} मि ${s} से` : `${m} min ${s} s`;
}
