import BacktestTag from "@/components/ui/BacktestTag";
import Skeleton from "@/components/ui/Skeleton";
import StateCard from "@/components/ui/StateCard";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Calibration, Lang } from "@/types";
import CalibrationChart from "./CalibrationChart";
import { bucketFor, splitBuckets } from "./chartGeometry";

export type CalibrationStatus = "loading" | "ready" | "missing" | "error";

interface Props {
  status: CalibrationStatus;
  calibration: Calibration | null;
  /** First chance of the selected ledger row: its bucket gets the callout. */
  selected: number | null;
  /** ISO date live forecasts start resolving, from the backtest file or the ledger summary. */
  liveFrom: string | null;
  onRetry: () => void;
}

/** "Jan 2024" from "2024-01-02". */
function monthYear(iso: string, lang: Lang): string {
  const [, month, year] = dateLong(iso, lang).split(" ");
  return `${month} ${year}`;
}

/** Split "Lead sentence. Rest." so the lead (the skill read-out) can be bold, as in the frame. */
function splitLead(text: string): [string, string] {
  const end = text.search(/[.।]\s/);
  return end < 0 ? [text, ""] : [text.slice(0, end + 1), text.slice(end + 2)];
}

/**
 * The only accuracy figures on this screen, all inside the card that carries the BACKTEST tag (spec 07 §3, §8).
 * Brier, skill read-out and caveat are printed from the API; a missing backtest shows "not run yet", never numbers.
 */
export default function CalibrationCard({ status, calibration, selected, liveFrom, onRetry }: Props) {
  const { t, lang } = useLang();
  const live = liveFrom ? (
    <p className="mt-2 text-[11.5px] text-muted font-semibold">
      {t("report.liveFrom", { date: dateLong(liveFrom, lang) })}
    </p>
  ) : null;

  let body;
  if (status === "ready" && calibration) {
    const c = calibration;
    const [lead, rest] = splitLead(c.readout[lang]);
    const { shown } = splitBuckets(c.buckets);
    const pick = selected === null ? null : bucketFor(selected, shown);
    const chartLabel =
      t("report.chartAria", {
        k: shown.length,
        brier: c.brier.toFixed(3),
        baseline: c.brier_baseline.toFixed(3),
        readout: lead,
      }) +
      (pick
        ? t("report.chartAriaPick", {
            lo: pick.lo,
            hi: pick.hi ?? 100,
            happened: Math.round(pick.happened_pct),
            n: pick.n,
          })
        : "");
    body = (
      <>
        <p className="text-[11.5px] font-semibold text-muted num flex items-center gap-1.5">
          <BacktestTag />
          {t("report.calRange", {
            from: monthYear(c.from, lang),
            to: monthYear(c.to, lang),
            n: c.n.toLocaleString("en-IN"),
          })}
        </p>
        <h2 className="mt-1 text-[16px] font-extrabold leading-tight">{t("report.calTitle")}</h2>
        <CalibrationChart buckets={c.buckets} selected={selected} label={chartLabel} />
        <dl className="mt-1.5 grid grid-cols-2 gap-2">
          <div className="rounded-xl bg-dost-soft px-3 py-2">
            <dt className="text-[10.5px] font-extrabold tracking-wide uppercase text-dost-deep">{t("report.brier")}</dt>
            <dd className="text-[28px] font-extrabold num leading-none mt-1" data-testid="brier">
              {c.brier.toFixed(3)}
            </dd>
          </div>
          <div className="rounded-xl bg-wait-soft px-3 py-2">
            <dt className="text-[10.5px] font-extrabold tracking-wide uppercase text-wait-deep">
              {t("report.baseline")}
            </dt>
            <dd
              className="text-[28px] font-extrabold num leading-none mt-1 text-wait-deep"
              data-testid="brier-baseline"
            >
              {c.brier_baseline.toFixed(3)}
            </dd>
          </div>
        </dl>
        <p className="mt-2 text-[13px] leading-snug">
          <b>{lead}</b> {rest}
        </p>
        <p className="mt-2 rounded-xl bg-skep-soft px-2.5 py-2 text-[12px] leading-[1.4]">
          <b>{t("report.caveat")}</b> {c.caveat[lang]}
        </p>
      </>
    );
  } else if (status === "loading") {
    body = (
      <div aria-busy="true">
        <Skeleton w={180} h={16} decorative />
        <Skeleton w="100%" h={210} className="mt-2" />
        <Skeleton w="100%" h={60} className="mt-2" decorative />
      </div>
    );
  } else if (status === "missing") {
    body = (
      <>
        <p className="text-[11.5px] font-semibold text-muted flex items-center gap-1.5">
          <BacktestTag />
        </p>
        <h2 className="mt-1 text-[16px] font-extrabold leading-tight">{t("report.calTitle")}</h2>
        <StateCard kind="empty" size="inline" title={t("report.notRun")} body={t("report.notRunBody")} />
        {live}
      </>
    );
  } else {
    body = (
      <StateCard
        kind="error"
        title={t("report.calError")}
        action={{ label: t("report.tryAgain"), onClick: onRetry, icon: "refresh" }}
        focusOnMount={false}
      />
    );
  }

  return (
    <section className="card p-3.5" aria-label={t("report.calTitle")}>
      {body}
    </section>
  );
}
