import { useLang } from "@/i18n";
import { dateLong, pct } from "@/lib/format";
import type { Backtest } from "@/types";
import { BT_PANEL, BacktestLink } from "./BacktestCard";
import { DEFAULT_STOP, round } from "./bookModel";
import { CHART, chartGeometry, stopHits } from "./chartGeometry";
import { monthYear } from "./dates";
import GuardNote from "./GuardNote";

/** The low's label sits under its dot, so it never collides with the stop label above the stop line. */
const LOW_LABEL_GAP = 17;

interface Props {
  /** Null while loading or when the backtest is missing; the panel then says so. */
  backtest: Backtest | null;
  /** Shown instead of the chart when there is no backtest. */
  emptyText: string;
  stop?: number;
}

/**
 * BACKTEST dips from the highest point (spec 15 §3.4, Logic 7): plain SVG with the dashed stop line and the
 * labelled low. The low is the minimum of `drawdown[]`, the same figure as the "Biggest dip" tile.
 */
export default function DrawdownChart({ backtest, emptyText, stop = DEFAULT_STOP }: Props) {
  const { t, lang } = useLang();
  const geo = backtest ? chartGeometry(backtest.drawdown, stop) : null;
  return (
    <section
      className={`${BT_PANEL} px-4 pt-3 pb-3 flex flex-col min-h-0 min-w-0`}
      aria-label={t("portfolio.chartTitle")}
    >
      <div className="flex items-center justify-between gap-2 h-[26px] flex-none">
        <h2 className="text-[15px] font-extrabold flex items-center gap-2 whitespace-nowrap">
          <BacktestLink />
          {t("portfolio.chartTitle")}
        </h2>
        {backtest ? (
          <span className="text-[12.5px] font-semibold text-muted whitespace-nowrap">
            {monthYear(backtest.from, lang)} – {monthYear(backtest.to, lang)}
          </span>
        ) : null}
      </div>
      {backtest && geo ? (
        <>
          <svg
            viewBox={`0 0 ${String(CHART.width)} ${String(CHART.height)}`}
            className="w-full mt-1 flex-none"
            role="img"
            aria-label={t("portfolio.chartAria", {
              from: monthYear(backtest.from, lang),
              to: monthYear(backtest.to, lang),
              low: pct(geo.low.pct),
              date: dateLong(geo.low.date, lang),
              stop: pct(stop, 0),
            })}
          >
            <line x1={CHART.left} x2={CHART.right} y1={geo.zeroY} y2={geo.zeroY} stroke="#E4DEEF" />
            <text x={CHART.left - 6} y={geo.zeroY + 4} textAnchor="end" fontSize="12" fill="#6E6880">
              0%
            </text>
            <path d={geo.area} fill="#EEF0FF" />
            <path d={geo.line} fill="none" stroke="#4F46E5" strokeWidth="1.8" strokeLinejoin="round" />
            <line
              x1={CHART.left}
              x2={CHART.right}
              y1={geo.stopY}
              y2={geo.stopY}
              stroke="#B42318"
              strokeWidth="1.6"
              strokeDasharray="6 4"
            />
            <text x={CHART.left - 6} y={geo.stopY + 4} textAnchor="end" fontSize="12" fill="#B42318" fontWeight="700">
              {pct(stop, 0)}
            </text>
            <text x={CHART.right} y={geo.stopY - 6} textAnchor="end" fontSize="12" fill="#B42318" fontWeight="800">
              {t("portfolio.chartStop", { stop: pct(stop, 0) })}
            </text>
            <circle cx={geo.low.x} cy={geo.low.y} r="4.5" fill="#fff" stroke="#1F1A2E" strokeWidth="2" />
            <text
              x={geo.low.x}
              y={geo.low.y + LOW_LABEL_GAP}
              textAnchor={geo.low.x > CHART.right - 80 ? "end" : geo.low.x < CHART.left + 80 ? "start" : "middle"}
              fontSize="12"
              fontWeight="800"
              fill="#1F1A2E"
            >
              {t("portfolio.chartLow", { pct: pct(geo.low.pct) })}
            </text>
          </svg>
          <p className="text-[13px] font-semibold mt-1">
            {geo.low.pct > stop
              ? t("portfolio.chartInside", { pts: round(geo.low.pct - stop, 1).toFixed(1) })
              : t("portfolio.chartHits", { n: stopHits(backtest.drawdown, stop) })}
          </p>
        </>
      ) : (
        <p className="flex-1 grid place-items-center text-[14px] font-bold text-muted">{emptyText}</p>
      )}
      <GuardNote text={t("portfolio.chartGuard")} className="mt-auto pt-2" />
    </section>
  );
}
