import { useLang } from "@/i18n";
import { inr, pct } from "@/lib/format";
import type { Portfolio, StressResult } from "@/types";
import DeRiskPlan from "./DeRiskPlan";
import FallBar from "./FallBar";
import GuardNote from "./GuardNote";
import Pill from "./Pill";
import { plainLabel, stateWords } from "./stressLabels";
import { cardState, isPreset, overshoot, rupeesAbout } from "./stressModel";
import WorstHit from "./WorstHit";

interface Props {
  result: StressResult;
  portfolio: Portfolio;
  stop: number;
}

const COL_HEAD = "text-[13px] font-extrabold text-muted uppercase tracking-wider";

/**
 * The selected what-if in three steps (spec 16 §3.3): how far the book would fall against the stop, which
 * holdings cost the most, and what the practice rule would do. `aria-live` announces a new selection by its title.
 */
export default function StressDetail({ result, portfolio, stop }: Props) {
  const { t } = useLang();
  const state = cardState(result);
  const breach = state === "breach";
  const title = isPreset(result.key)
    ? t("portfolio.detailTitle", { plain: plainLabel(result, t) })
    : t("portfolio.detailTitleCustom", { label: result.label });
  const stopText = pct(stop, 0);
  const pill = breach
    ? t("portfolio.stateBreachBy", {
        stop: stopText,
        pts: overshoot(result.portfolio_pct, portfolio.drawdown_pct, stop).toFixed(1),
      })
    : stateWords(state, stopText, t);
  const stocks = 100 - portfolio.cash_pct;
  return (
    <section
      className="card px-[18px] py-4 flex-1 min-h-0 flex flex-col"
      aria-labelledby="stress-detail-title"
      aria-live="polite"
    >
      <div className="flex items-center justify-between gap-4 h-[26px] flex-none">
        <h2 id="stress-detail-title" className="text-[17px] font-extrabold truncate">
          {title}
        </h2>
        <span className="text-[12.5px] font-semibold text-muted whitespace-nowrap">{t("portfolio.madeUp")}</span>
      </div>
      <div className="grid grid-cols-[330px_330px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] gap-5 mt-3 flex-1 min-h-0">
        <div className="flex flex-col min-h-0">
          <h3 className={COL_HEAD}>{t("portfolio.colFall")}</h3>
          <div className="flex items-end gap-3 mt-1">
            <b className={`text-[46px] leading-[50px] font-extrabold num ${breach ? "text-bear-deep" : ""}`}>
              {pct(result.portfolio_pct)}
            </b>
            <p className="pb-1.5 text-[13.5px] font-bold leading-tight max-w-[150px]">
              {t("portfolio.aboutRupees", { amount: inr(rupeesAbout(portfolio.value, result.portfolio_pct)) })}
            </p>
          </div>
          <Pill tone={breach ? "over" : "ok"} className="self-start mt-2">
            {pill}
          </Pill>
          <FallBar
            beforePct={result.portfolio_pct}
            afterPct={breach ? (result.after_plan_pct ?? null) : null}
            stopPct={stop}
            breaches={breach}
          />
          <p className="text-[13.5px] leading-[20px] font-medium mt-3">
            {t("portfolio.bookSplit", {
              stocks: pct(stocks, 0, false),
              cash: pct(portfolio.cash_pct, 0, false),
              pct: pct(result.portfolio_pct),
            })}
          </p>
          <GuardNote text={t("portfolio.wiGuard")} className="mt-auto" />
        </div>
        <div className="flex flex-col border-l border-line pl-5 min-h-0">
          <h3 className={COL_HEAD}>{t("portfolio.colWorst")}</h3>
          <WorstHit result={result} portfolio={portfolio} />
          <p className="text-[12.5px] text-muted font-medium leading-snug mt-auto">{t("portfolio.costNote")}</p>
        </div>
        <DeRiskPlan result={result} portfolio={portfolio} stop={stop} />
      </div>
    </section>
  );
}
