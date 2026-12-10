import { Link } from "react-router";
import { LiveTag } from "@/components/ui/BacktestTag";
import Meter from "@/components/ui/Meter";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { nextFillDate } from "@/features/portfolio/components/bookModel";
import { dayMonth, inr, pct } from "@/lib/format";
import type { Limit, Portfolio } from "@/types";
import CardError from "./CardError";
import { direction, limitDetail } from "./homeModel";

const LIMIT_LABEL = {
  position: "home.limitPosition",
  sector: "home.limitSector",
  drawdown: "home.limitDrawdown",
} as const satisfies Record<Limit["key"], string>;

const MOVE = {
  up: { cls: "text-bull-deep", glyph: "▲ " },
  down: { cls: "text-bear-deep", glyph: "▼ " },
  flat: { cls: "text-muted", glyph: "" },
} as const;

interface Props {
  portfolio: Portfolio | null;
  failed: boolean;
  onRetry: () => void;
}

/**
 * The live paper book: value, change since start, the three limit meters, how many paper trades wait for their
 * fill close, and the paper-only line.
 */
export default function PortfolioMini({ portfolio, failed, onRetry }: Props) {
  const { t } = useLang();
  return (
    <section className="card px-4 py-3" aria-label={t("home.pfTitle")}>
      <div className="flex items-center gap-2">
        <h2 className="text-[16px] font-extrabold whitespace-nowrap">{t("home.pfTitle")}</h2>
        <LiveTag />
        {portfolio && portfolio.queued.length > 0 ? (
          <Waiting portfolio={portfolio} />
        ) : portfolio ? (
          <span className="text-[12px] font-semibold text-muted">{t("home.pfDay", { n: portfolio.day })}</span>
        ) : null}
        <Link to="/portfolio" className="ml-auto text-[13px] font-bold text-dost flex items-center gap-1">
          {t("home.pfOpen")}
          <Icon id="i-chev" className="w-4 h-4" />
        </Link>
      </div>
      {portfolio ? (
        <Book portfolio={portfolio} />
      ) : (
        <div className="mt-3">
          {failed ? <CardError message={t("home.pfError")} onRetry={onRetry} /> : <Skeleton w="100%" h={170} />}
        </div>
      )}
      <p className="gr mt-3">
        <Icon id="i-cap" />
        <span>
          <b>{t("home.pfGuardLead")}</b> {t("home.pfGuard")}
        </span>
      </p>
    </section>
  );
}

function Book({ portfolio }: { portfolio: Portfolio }) {
  const { t } = useLang();
  const move = MOVE[direction(portfolio.change_pct)];
  return (
    <>
      <div className="mt-1.5 flex items-baseline flex-wrap gap-x-2.5">
        <p className="text-[30px] font-extrabold num leading-none">{inr(portfolio.value)}</p>
        <p className={`text-[14px] font-bold num ${move.cls}`}>
          {move.glyph}
          {pct(Math.abs(portfolio.change_pct), 2, false)}
        </p>
        <p className="text-[12.5px] font-semibold text-muted num">
          {t("home.pfFrom", { value: inr(portfolio.start_value) })}
        </p>
      </div>
      <div className="mt-2.5 space-y-1.5">
        {portfolio.limits.map((limit) => (
          <Meter
            key={limit.key}
            label={t(LIMIT_LABEL[limit.key])}
            detail={withDot(limitDetail(portfolio, limit.key))}
            current={limit.current}
            limit={limit.limit}
            state={limit.state}
          />
        ))}
      </div>
    </>
  );
}

/**
 * A compact "⏳ 3 waiting" chip in place of the day count while paper trades wait for their fill close (a full
 * line would push Home past 900px). Screen readers get the whole sentence with the next fill date.
 */
function Waiting({ portfolio }: { portfolio: Portfolio }) {
  const { t, lang } = useLang();
  const { queued } = portfolio;
  const next = nextFillDate(queued);
  if (next === null) return null;
  const date = dayMonth(next, lang);
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-wait-soft px-2 py-0.5 text-[12px] font-bold text-wait-deep whitespace-nowrap">
      <Icon id="i-hourglass" className="w-3.5 h-3.5 flex-none" />
      <span aria-hidden="true">{t("home.pfQueuedChip", { n: queued.length })}</span>
      <span className="sr-only">
        {queued.length === 1 ? t("home.pfQueuedOne", { date }) : t("home.pfQueuedMany", { n: queued.length, date })}
      </span>
    </span>
  );
}

/** "· Reliance", the frame's separator before a limit's detail. */
function withDot(detail: string | undefined): string | undefined {
  return detail ? `· ${detail}` : undefined;
}
