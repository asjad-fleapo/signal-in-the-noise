import { useRef, type KeyboardEvent } from "react";
import { useLang } from "@/i18n";
import { panelId, tabId, type Tab } from "./logic";

interface Props {
  tab: Tab;
  onChange: (tab: Tab) => void;
}

const TABS: Tab[] = ["team", "verdict"];
const SELECTED =
  "aria-selected:bg-white aria-selected:text-ink aria-selected:shadow-[0_4px_12px_-6px_rgba(31,26,46,.35)]";

/** The two research views as an ARIA tab list: Left / Right / Home / End move between tabs (spec 03 §9). */
export default function ResearchTabs({ tab, onChange }: Props) {
  const { t } = useLang();
  const refs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});

  const onKey = (e: KeyboardEvent) => {
    const i = TABS.indexOf(tab);
    const moves = new Map([
      ["ArrowRight", i + 1],
      ["ArrowLeft", i - 1],
      ["Home", 0],
      ["End", TABS.length - 1],
    ]);
    const to = moves.get(e.key);
    if (to === undefined) return;
    e.preventDefault();
    const next = TABS[(to + TABS.length) % TABS.length];
    onChange(next);
    refs.current[next]?.focus();
  };

  return (
    <div className="seg" role="tablist" aria-label={t("research.tabsAria")}>
      {TABS.map((k) => (
        <button
          key={k}
          ref={(el) => {
            refs.current[k] = el;
          }}
          type="button"
          role="tab"
          id={tabId(k)}
          aria-selected={tab === k}
          aria-controls={panelId(k)}
          tabIndex={tab === k ? 0 : -1}
          className={`text-[15px]! px-4! min-h-11 ${SELECTED}`}
          onClick={() => onChange(k)}
          onKeyDown={onKey}
        >
          {t(k === "team" ? "research.tabTeam" : "research.tabVerdict")}
        </button>
      ))}
    </div>
  );
}
