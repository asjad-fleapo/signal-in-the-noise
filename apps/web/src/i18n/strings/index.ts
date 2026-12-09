/**
 * Every screen's string namespace. A screen adds keys only to its own `strings/<area>.ts`; they become
 * `t("<area>.<key>")` with a typed key, with no edit here or anywhere else.
 */
import type { Lang } from "@/types";
import behind from "./behind";
import explain from "./explain";
import home from "./home";
import news from "./news";
import onboarding from "./onboarding";
import portfolio from "./portfolio";
import report from "./report";
import research from "./research";
import shock from "./shock";
import shockResult from "./shockResult";
import sources from "./sources";
import state from "./state";

export const NAMESPACES = {
  home,
  research,
  sources,
  report,
  news,
  shock,
  shockResult,
  portfolio,
  explain,
  behind,
  onboarding,
  state,
};

type Namespaces = typeof NAMESPACES;

/** `"<area>.<key>"` for every key in every namespace's English table. */
export type AreaKey = {
  [N in keyof Namespaces]: `${N}.${Extract<keyof Namespaces[N]["en"], string>}`;
}[keyof Namespaces];

/** All namespaces of one language, flattened to `area.key → text`. */
export function areaStrings(lang: Lang): Record<AreaKey, string> {
  const out: Record<string, string> = {};
  for (const [area, dict] of Object.entries(NAMESPACES)) {
    for (const [key, text] of Object.entries(dict[lang])) out[`${area}.${key}`] = text;
  }
  return out;
}
