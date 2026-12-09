import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { pct } from "@/lib/format";
import type { Portfolio, StressResult } from "@/types";
import Pill from "./Pill";
import { planView } from "./stressModel";

interface Props {
  result: StressResult;
  portfolio: Pick<Portfolio, "holdings" | "cash_pct" | "drawdown_pct">;
  stop: number;
}

const ROW = "border-t border-[#D9DBFA]";
const TH = "pb-1 font-extrabold";

/** One decimal, dropped when whole: 18, 30.2 (weights here are never negative). */
function oneDp(n: number): string {
  const r = Math.round(n * 10) / 10;
  return Number.isInteger(r) ? String(r) : r.toFixed(1);
}

const w = (n: number) => `${oneDp(n)}%`;

/**
 * What the practice portfolio rule would do (spec 16 §3.3): conditional, third person, never applied from here.
 * Inside the stop it says the rule would do nothing; past it, a before → after table for each trimmed position
 * and cash, and the same what-if after the plan (from the API's `after_plan_pct`, hidden when absent).
 */
export default function DeRiskPlan({ result, portfolio, stop }: Props) {
  const { t, lang } = useLang();
  const plan = result.plan;
  if (!plan || plan.length === 0) {
    return (
      <section className="rounded-2xl bg-bull-soft px-4 py-3 flex flex-col gap-2" aria-label={t("portfolio.planTitle")}>
        <h3 className="text-[15px] font-extrabold text-bull-deep">{t("portfolio.planTitle")}</h3>
        <p className="flex items-center gap-2 text-[15px] font-extrabold">
          <span className="grid place-items-center w-6 h-6 rounded-full bg-bull text-white" aria-hidden="true">
            <Icon id="i-check" className="w-4 h-4" />
          </span>
          {t("portfolio.planNothing")}
        </p>
        <p className="text-[13px] font-medium text-wait-deep">{t("portfolio.planNothingBody")}</p>
        {result.plan_text && lang === "en" ? <p className="sr-only">{result.plan_text}</p> : null}
      </section>
    );
  }
  const view = planView(plan, portfolio);
  const after = result.after_plan_pct ?? null;
  return (
    <section className="rounded-2xl bg-dost-soft px-4 py-3 flex flex-col min-h-0" aria-label={t("portfolio.planTitle")}>
      <h3 className="text-[15px] font-extrabold text-dost-deep">{t("portfolio.planTitle")}</h3>
      <p className="text-[12.5px] font-semibold text-wait-deep mt-0.5">{t("portfolio.planRule")}</p>
      {result.plan_text && lang === "en" ? <p className="sr-only">{result.plan_text}</p> : null}
      <table className="w-full text-[13.5px] num mt-2">
        <thead>
          <tr className="text-[11px] uppercase tracking-wider text-muted text-left">
            <th scope="col" className={TH}>
              {t("portfolio.colPosition")}
            </th>
            <th scope="col" className={`${TH} text-right`}>
              {t("portfolio.colBefore")}
            </th>
            <th scope="col" className="pb-1 w-7">
              <span className="sr-only">→</span>
            </th>
            <th scope="col" className={TH}>
              {t("portfolio.colAfter")}
            </th>
            <th scope="col" className={`${TH} text-right`}>
              {t("portfolio.colChange")}
            </th>
          </tr>
        </thead>
        <tbody>
          {view.rows.map((r) => (
            <tr key={r.ticker} className={ROW}>
              <td className="py-[3px] font-bold whitespace-nowrap">
                <Link to={`/research/${encodeURIComponent(r.ticker)}`} className="hover:underline">
                  {r.name}
                </Link>
              </td>
              <td className="text-right">{pct(r.from, 1, false)}</td>
              <td className="text-center text-dost" aria-hidden="true">
                →
              </td>
              <td className="font-extrabold">{pct(r.to, 1, false)}</td>
              <td className="text-right font-semibold text-wait-deep whitespace-nowrap">
                {t("portfolio.trim", { n: (r.from - r.to).toFixed(1) })}
              </td>
            </tr>
          ))}
          <tr className={ROW}>
            <td className="py-[3px] font-bold">{t("portfolio.cashRow")}</td>
            <td className="text-right">{w(view.cashFrom)}</td>
            <td className="text-center text-dost" aria-hidden="true">
              →
            </td>
            <td className="font-extrabold">{w(view.cashTo)}</td>
            <td className="text-right font-semibold text-wait-deep whitespace-nowrap">
              {t("portfolio.raise", { n: oneDp(view.cashTo - view.cashFrom) })}
            </td>
          </tr>
        </tbody>
      </table>
      {after !== null ? (
        <div className="mt-auto rounded-xl bg-white border border-[#D9DBFA] px-3 py-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[12.5px] font-bold text-muted">{t("portfolio.afterTitle")}</p>
            {after + portfolio.drawdown_pct > stop ? <Pill tone="ok">{t("portfolio.stateInside")}</Pill> : null}
          </div>
          <p className="num flex items-baseline gap-2 whitespace-nowrap">
            <s className="text-[18px] text-muted">{pct(result.portfolio_pct)}</s>
            <span aria-hidden="true">→</span>
            <b className="text-[28px] leading-[32px] font-extrabold">{pct(after)}</b>
            {view.sector ? (
              <span className="ml-auto text-[12.5px] font-semibold text-muted truncate">
                {view.sector.name} {w(view.sector.from)} → {w(view.sector.to)}
              </span>
            ) : null}
          </p>
        </div>
      ) : null}
    </section>
  );
}
