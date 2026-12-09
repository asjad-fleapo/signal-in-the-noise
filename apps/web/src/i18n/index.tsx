import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Lang } from "@/types";
import en, { type ShellKey } from "./en";
import hi from "./hi";
import { type AreaKey, areaStrings } from "./strings";

/** Any UI string: a shell key (`nav.home`) or a screen key (`state.emptyTitle`) from `strings/<area>.ts`. */
export type StringKey = ShellKey | AreaKey;

const DICTS: Record<Lang, Record<StringKey, string>> = {
  en: { ...en, ...areaStrings("en") },
  hi: { ...hi, ...areaStrings("hi") },
};
const STORAGE_KEY = "dost.lang";

function readLang(): Lang {
  try {
    return localStorage.getItem(STORAGE_KEY) === "hi" ? "hi" : "en";
  } catch {
    return "en";
  }
}

type T = (key: StringKey, vars?: Record<string, string | number>) => string;
interface LangCtx {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: T;
}

const Ctx = createContext<LangCtx | null>(null);

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.body.dataset.lang = lang; // tokens.css shows .en / .hi spans from this
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try {
      localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* private mode: language just won't persist */
    }
  }, []);

  const t = useCallback<T>(
    (key, vars) => {
      let s = DICTS[lang][key];
      if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
      return s;
    },
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useLang(): LangCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error("useLang must be used inside <LangProvider>");
  return v;
}
