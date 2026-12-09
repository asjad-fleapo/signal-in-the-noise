import type { StringKey } from "@/i18n";
import type { StressResult } from "@/types";
import { type CardState, isPreset } from "./stressModel";

type T = (key: StringKey, vars?: Record<string, string | number>) => string;

/** The plain label of a card ("NIFTY 50 falls 10%"), from i18n by key; a custom run says "Your own what-if". */
export function plainLabel(result: StressResult, t: T): string {
  return isPreset(result.key) ? t(`portfolio.plain_${result.key}`) : t("portfolio.plain_custom");
}

/** The technical line: translated for presets, the API's own label (built from the sliders) for a custom run. */
export function techLabel(result: StressResult, t: T): string {
  return isPreset(result.key) ? t(`portfolio.tech_${result.key}`) : result.label;
}

/** The state pill's words for a card. */
export function stateWords(state: CardState, stop: string, t: T): string {
  if (state === "breach") return t("portfolio.stateBreach", { stop });
  if (state === "inside") return t("portfolio.stateInside");
  return t(state === "gain" ? "portfolio.stateGain" : "portfolio.stateFlat");
}
