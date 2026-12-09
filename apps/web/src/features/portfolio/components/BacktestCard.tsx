import { Link } from "react-router";
import BacktestTag from "@/components/ui/BacktestTag";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { pct } from "@/lib/format";
import type { Backtest } from "@/types";
import { DEFAULT_STOP, monthsBetween } from "./bookModel";
import { monthYear } from "./dates";

export type BacktestStatus = "loading" | "ready" | "missing" | "error";

interface Props {
  status: BacktestStatus;
  backtest: Backtest | null;
  onRetry: () => void;
}

/** The dashed BACKTEST panel style: a different border from the solid LIVE card, not only a colour. */
export const BT_PANEL = "bg-[#FBFAFE] border-2 border-dashed border-[#A9A2BF] rounded-[20px]";

/** A BACKTEST tag that links to the report card, where the full method is (spec 15 §2). */
export function BacktestLink() {
  const { t } = useLang();
  return (
    <Link to="/report-card" className="inline-flex rounded-md" title={t("portfolio.btLink")}>
      <BacktestTag />
      <span className="sr-only">{t("portfolio.btLink")}</span>
    </Link>
  );
}

/**
 * The same rules tried on past years (spec 15 §3.2): four BACKTEST numbers and the caveat inside a dashed panel.
 * A missing backtest says "not run yet"; nothing is ever estimated or borrowed from the live book.
 */
export default function BacktestCard({ status, backtest, onRetry }: Props) {
  const { t, lang } = useLang();
  return (
    <section className={`${BT_PANEL} px-[18px] py-4 flex flex-col min-w-0`} aria-label={t("portfolio.btTitle")}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-extrabold flex items-center gap-2 whitespace-nowrap">
          <BacktestLink />
          {t("portfolio.btTitle")}
        </h2>
        {backtest ? (
          <span className="text-[12.5px] font-bold text-muted truncate">
            {t("portfolio.btRange", { from: monthYear(backtest.from, lang), to: monthYear(backtest.to, lang) })}
          </span>
        ) : null}
      </div>
      {status === "ready" && backtest ? (
        <Stats backtest={backtest} />
      ) : (
        <Placeholder status={status} onRetry={onRetry} />
      )}
    </section>
  );
}

function Placeholder({ status, onRetry }: { status: BacktestStatus; onRetry: () => void }) {
  const { t } = useLang();
  if (status === "loading" || status === "ready") return <Skeleton w="100%" h={140} className="mt-3" />;
  const missing = status === "missing";
  return (
    <div className="mt-3 flex-1 flex flex-col items-start justify-center gap-2" role="status">
      <p className="text-[16px] font-extrabold">{t(missing ? "portfolio.btMissing" : "portfolio.btError")}</p>
      {missing ? (
        <p className="text-[13px] text-muted font-medium">{t("portfolio.btMissingBody")}</p>
      ) : (
        <button
          type="button"
          className="btn-sec h-10 px-4 text-[14px] inline-flex items-center gap-2"
          onClick={onRetry}
        >
          <Icon id="i-refresh" className="w-4 h-4" />
          {t("portfolio.tryAgain")}
        </button>
      )}
    </div>
  );
}

function Stats({ backtest }: { backtest: Backtest }) {
  const { t, lang } = useLang();
  const tiles = [
    {
      label: t("portfolio.btGrowth"),
      value: pct(backtest.cagr_pct, 1, false),
      sub: t("portfolio.btGrowthSub", { n: pct(backtest.nifty_cagr_pct, 1, false) }),
    },
    {
      label: t("portfolio.btSmooth"),
      value: backtest.sharpe.toFixed(2),
      sub: t("portfolio.btSmoothSub", { n: backtest.nifty_sharpe.toFixed(2) }),
    },
    {
      label: t("portfolio.btDip"),
      value: pct(backtest.max_drawdown_pct),
      sub: t("portfolio.btDipSub", { stop: pct(DEFAULT_STOP, 0) }),
    },
    {
      label: t("portfolio.btMonth"),
      value: pct(backtest.worst_month_pct),
      sub: t("portfolio.btMonthSub", { n: monthsBetween(backtest.from, backtest.to) }),
    },
  ];
  return (
    <>
      <dl className="grid grid-cols-4 gap-2.5 mt-2.5">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-2xl bg-white border border-line px-3 py-2.5 flex flex-col">
            <dt className="text-[12.5px] font-bold text-muted whitespace-nowrap">{tile.label}</dt>
            <dd className="text-[30px] leading-[36px] font-extrabold num">{tile.value}</dd>
            <dd className="text-[12.5px] font-semibold text-muted num whitespace-nowrap">{tile.sub}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-auto text-[12.5px] leading-[18px] text-wait-deep font-medium flex gap-2">
        <Icon id="i-tri" className="w-4 h-4 flex-none mt-px text-skep-deep" />
        <span>{backtest.caveat[lang]}</span>
      </p>
    </>
  );
}
