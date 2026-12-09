import { dateLong } from "@/lib/format";
import type { Lang } from "@/types";

/** "Jan 2024" / "जनवरी 2024": a backtest range end, from an ISO date (the day is dropped). */
export function monthYear(iso: string, lang: Lang): string {
  return dateLong(iso, lang).split(" ").slice(1).join(" ");
}
