import { NavLink } from "react-router";
import { useLang } from "@/i18n";

const TAB =
  "px-3.5 py-2 rounded-[11px] font-bold text-[14px] text-muted whitespace-nowrap " +
  "aria-[current=page]:bg-white aria-[current=page]:text-ink aria-[current=page]:shadow-[0_4px_12px_-6px_rgba(31,26,46,.35)]";

/**
 * The Overview / What if…? switch shared by both portfolio routes (spec 15 §3.1, spec 16 §3.1).
 * NavLink marks the link of the current route with `aria-current="page"` (Overview matches `/portfolio` only).
 */
export default function PortfolioTabs() {
  const { t } = useLang();
  return (
    <nav aria-label={t("portfolio.tabsAria")} className="seg flex-none">
      <NavLink to="/portfolio" end className={TAB}>
        {t("portfolio.tabOverview")}
      </NavLink>
      <NavLink to="/portfolio/what-if" className={TAB}>
        {t("portfolio.tabWhatIf")}
      </NavLink>
    </nav>
  );
}
