/**
 * Declare a namespace's tables: `defineStrings({ title: "…" }, { title: "…" })`.
 * The Hindi table must have exactly the English keys, so a missing translation fails the type check.
 */
export function defineStrings<const E extends Record<string, string>>(
  en: E,
  hi: Record<keyof E, string>,
): { en: E; hi: Record<keyof E, string> } {
  return { en, hi };
}
