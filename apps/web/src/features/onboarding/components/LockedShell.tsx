import GuardrailFooter from "@/components/shell/GuardrailFooter";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang, type StringKey } from "@/i18n";

/** Sidebar entries drawn as plain labels: nothing here is a link while the card is up. */
const NAV: { icon: string; label: StringKey }[] = [
  { icon: "t-home", label: "nav.home" },
  { icon: "t-research", label: "nav.research" },
  { icon: "t-report", label: "nav.report" },
  { icon: "t-feed", label: "nav.news" },
  { icon: "t-shock", label: "nav.shock" },
  { icon: "t-port", label: "nav.portfolio" },
  { icon: "t-learn", label: "nav.explain" },
  { icon: "t-behind", label: "nav.behind" },
];
const TICKS = ["t1", "t2", "t3", "t4", "t5"];
const ROWS = ["r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8"];

/**
 * The app shell as it sits under the onboarding card (spec 01 §3): the same grid, labels in the current
 * language, and skeletons where every number would be. It fetches nothing and renders no data, so no price,
 * forecast or portfolio value can be read; `inert` keeps it out of the Tab order and the accessibility tree.
 */
export default function LockedShell() {
  const { t, lang } = useLang();
  return (
    <div className="app" inert data-testid="locked-shell">
      <aside className="side">
        <div className="flex items-center gap-2.5 px-2 pb-4">
          <span className="w-9 h-9 rounded-xl bg-dost grid place-items-center text-white flex-none">
            <Icon id="logo" className="w-5 h-5" />
          </span>
          <span className="leading-tight">
            <span className="block font-extrabold text-[14.5px]">{t("brand.name")}</span>
            <span className="block text-[11px] font-semibold text-muted">
              {t("brand.tag")} <span className="text-coral-deep">{t("brand.dost")}</span>
            </span>
          </span>
        </div>
        <div className="flex flex-col gap-0.5">
          {NAV.map((n) => (
            <span key={n.label} className="nav">
              <Icon id={n.icon} />
              <span>{t(n.label)}</span>
            </span>
          ))}
        </div>
        <div className="mt-auto space-y-2">
          <div className="rounded-2xl bg-cream border border-line p-3">
            <p className="text-[10.5px] font-extrabold tracking-[.08em] text-muted uppercase">{t("side.lastRun")}</p>
            <Skeleton h={16} className="mt-1.5 w-3/4" decorative />
          </div>
          <div className="rounded-2xl bg-dost-soft p-3">
            <p className="text-[10.5px] font-extrabold tracking-[.08em] text-dost-deep uppercase">
              {t("side.practice")} <span className="lv">{t("side.paper")}</span>
            </p>
            <Skeleton h={20} className="mt-1.5 w-2/3" decorative />
          </div>
        </div>
      </aside>

      <header className="top">
        <div className="flex items-center gap-4">
          {TICKS.map((k) => (
            <Skeleton key={k} w={96} h={16} decorative />
          ))}
        </div>
        <div className="ml-auto seg !rounded-xl !p-[3px]">
          <button type="button" className="!py-1.5 !px-3 !text-[13px] !rounded-[9px]" aria-pressed={lang === "en"}>
            EN
          </button>
          <button type="button" className="deva !py-1.5 !px-3 !text-[13px] !rounded-[9px]" aria-pressed={lang === "hi"}>
            हिं
          </button>
        </div>
      </header>

      <main className="main opacity-70">
        <Skeleton w={220} h={14} decorative />
        <Skeleton w={520} h={32} className="mt-3" decorative />
        <div className="mt-5 grid grid-cols-[1fr_400px] gap-5">
          <div className="space-y-4">
            <div className="card h-[88px] p-5 flex items-center gap-4">
              <Skeleton w={48} h={48} className="!rounded-full" decorative />
              <Skeleton w={420} h={14} decorative />
            </div>
            <div className="card p-5 space-y-4">
              {ROWS.map((k) => (
                <Skeleton key={k} w="100%" h={36} decorative />
              ))}
            </div>
          </div>
          <div className="space-y-4">
            <div className="card h-[300px] p-4 space-y-3">
              <Skeleton w={220} h={20} decorative />
              <Skeleton w="100%" h={92} decorative />
            </div>
            <div className="card h-[230px] p-4 space-y-3">
              <Skeleton w={180} h={20} decorative />
              <Skeleton w="100%" h={12} decorative />
            </div>
          </div>
        </div>
      </main>

      <GuardrailFooter />
    </div>
  );
}
