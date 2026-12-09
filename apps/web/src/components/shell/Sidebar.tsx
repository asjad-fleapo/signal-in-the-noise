import { NavLink } from "react-router";
import { useLang, type StringKey } from "@/i18n";
import { duration, inr, istShort, pct } from "@/lib/format";
import { Icon } from "@/components/ui/Sprite";
import { useShellData } from "./ShellData";
import { useNavTicker } from "./useNavTicker";

export type NavKey = "home" | "research" | "report" | "news" | "shock" | "portfolio" | "explain" | "behind";

const NAV: { key: NavKey; to: (ticker: string) => string; icon: string; label: StringKey; star?: boolean }[] = [
  { key: "home", to: () => "/", icon: "t-home", label: "nav.home" },
  { key: "research", to: (ticker) => `/research/${ticker}`, icon: "t-research", label: "nav.research" },
  { key: "report", to: () => "/report-card", icon: "t-report", label: "nav.report" },
  { key: "news", to: () => "/news", icon: "t-feed", label: "nav.news" },
  { key: "shock", to: () => "/shock", icon: "t-shock", label: "nav.shock", star: true },
  { key: "portfolio", to: () => "/portfolio", icon: "t-port", label: "nav.portfolio" },
  { key: "explain", to: (ticker) => `/explain/${ticker}`, icon: "t-learn", label: "nav.explain" },
  { key: "behind", to: () => "/behind", icon: "t-behind", label: "nav.behind" },
];

/** Brand, main nav, and the "Last run" / "Practice money" cards (honest empty states until those APIs exist). */
export default function Sidebar() {
  const { t, lang } = useLang();
  const { lastRun, portfolio, caughtToday, loaded } = useShellData();
  const ticker = useNavTicker();

  return (
    <aside className="side">
      <NavLink to="/" className="flex items-center gap-2.5 px-2 pb-4">
        <span className="w-9 h-9 rounded-xl bg-dost grid place-items-center text-white flex-none">
          <Icon id="logo" className="w-5 h-5" />
        </span>
        <span className="leading-tight">
          <span className="block font-extrabold text-[14.5px]">{t("brand.name")}</span>
          <span className="block text-[11px] font-semibold text-muted">
            {t("brand.tag")} <span className="text-coral-deep">{t("brand.dost")}</span>
          </span>
        </span>
      </NavLink>

      <nav className="flex flex-col gap-0.5" aria-label={t("nav.aria")}>
        {NAV.map((n) => (
          <NavLink key={n.key} to={n.to(ticker)} data-nav={n.key} className={"nav" + (n.star ? " star" : "")}>
            <Icon id={n.icon} />
            <span>{t(n.label)}</span>
            {n.key === "news" && caughtToday ? (
              <span className="ml-auto min-w-5 h-5 px-1.5 rounded-full bg-bear-soft text-bear-deep text-[11px] font-extrabold grid place-items-center num">
                {caughtToday}
              </span>
            ) : null}
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto space-y-2">
        <div className="rounded-2xl bg-cream border border-line p-3">
          <p className="text-[10.5px] font-extrabold tracking-[.08em] text-muted uppercase">{t("side.lastRun")}</p>
          {!loaded ? (
            <>
              <div className="sk h-4 mt-1.5 w-3/4" />
              <div className="sk h-3 mt-1.5 w-full" />
            </>
          ) : lastRun ? (
            <>
              <p className="mt-1 text-[13px] font-bold flex items-center gap-1.5">
                <span className={"w-2 h-2 rounded-full " + (lastRun.status === "done" ? "bg-bull" : "bg-skep")} />
                <span className="num">
                  #{lastRun.id} · {istShort(lastRun.committed_at ?? lastRun.started_at, lang)}
                </span>
              </p>
              <p className="text-[11.5px] text-muted font-medium num">
                {t("side.stocks", { done: lastRun.stocks_done, total: lastRun.stocks_total })} · {inr(lastRun.cost.inr)}{" "}
                · {duration(lastRun.cost.seconds, lang)}
              </p>
            </>
          ) : (
            <>
              <p className="mt-1 text-[13px] font-bold flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-wait" />
                {t("side.noRun")}
              </p>
              <p className="text-[11.5px] text-muted font-medium">{t("side.noRunDetail")}</p>
            </>
          )}
        </div>

        <div className="rounded-2xl bg-dost-soft p-3">
          <p className="text-[10.5px] font-extrabold tracking-[.08em] text-dost-deep uppercase flex items-center gap-1.5">
            {t("side.practice")}
            <span className="lv">{t("side.paper")}</span>
          </p>
          {!loaded ? (
            <>
              <div className="sk h-5 mt-1.5 w-2/3" />
              <div className="sk h-3 mt-1.5 w-full" />
            </>
          ) : portfolio ? (
            <>
              <p className="mt-1 text-[17px] font-extrabold num">{inr(portfolio.value)}</p>
              <p className="text-[11.5px] text-dost-deep font-semibold num">
                {pct(portfolio.change_pct, 2)} · {t("side.day", { n: portfolio.day })} · {t("side.notReal")}
              </p>
            </>
          ) : (
            <>
              <p className="mt-1 text-[15px] font-extrabold">{t("side.notStarted")}</p>
              <p className="text-[11.5px] text-dost-deep font-semibold">{t("side.notStartedDetail")}</p>
            </>
          )}
        </div>
      </div>
    </aside>
  );
}
