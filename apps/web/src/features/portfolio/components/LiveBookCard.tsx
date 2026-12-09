import type { ReactNode } from "react";
import { LiveTag } from "@/components/ui/BacktestTag";
import Skeleton from "@/components/ui/Skeleton";
import { useLang } from "@/i18n";
import { dateLong, inr, pct } from "@/lib/format";
import type { Portfolio } from "@/types";
import { SHARPE_DAYS, direction, sharpeDaysDone, vsNifty } from "./bookModel";

const MOVE = {
  up: { cls: "text-bull-deep", glyph: "▲" },
  down: { cls: "text-bear-deep", glyph: "▼" },
  flat: { cls: "text-muted", glyph: "" },
} as const;

interface Props {
  /** Null while loading: the LIVE tag still renders so the two panels are told apart at once. */
  portfolio: Portfolio | null;
  /** Prices are older than the market strip allows. */
  stale?: boolean;
}

/**
 * The live paper book (spec 15 §3.2): value, change since the start, NIFTY since the start, Sharpe progress and
 * cash. Nothing from the backtest is ever shown here, and no Sharpe number appears before 20 trading days.
 */
export default function LiveBookCard({ portfolio, stale = false }: Props) {
  const { t, lang } = useLang();
  return (
    <section className="card px-[18px] py-4 flex flex-col min-w-0" aria-label={t("portfolio.liveTitle")}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-extrabold flex items-center gap-2 whitespace-nowrap">
          <LiveTag />
          {t("portfolio.liveTitle")}
        </h2>
        {portfolio && portfolio.day > 0 ? (
          <span className="text-[12.5px] font-bold text-muted truncate">
            {t("portfolio.dayStarted", { n: portfolio.day, date: dateLong(portfolio.started_on, lang) })}
          </span>
        ) : null}
      </div>
      {portfolio ? <Book portfolio={portfolio} stale={stale} /> : <Skeleton w="100%" h={150} className="mt-3" />}
    </section>
  );
}

function Book({ portfolio, stale }: { portfolio: Portfolio; stale: boolean }) {
  const { t } = useLang();
  if (portfolio.day === 0) {
    return (
      <p className="mt-3 text-[20px] font-extrabold num">
        {inr(portfolio.start_value)} <span className="text-[15px] text-muted">· {t("portfolio.waiting")}</span>
      </p>
    );
  }
  const gain = portfolio.value - portfolio.start_value;
  const move = MOVE[direction(portfolio.change_pct)];
  const amount = inr(Math.abs(gain));
  const moveWords =
    direction(gain) === "flat"
      ? t("portfolio.noChange")
      : t(gain > 0 ? "portfolio.upBy" : "portfolio.downBy", { amount });
  return (
    <>
      <div className="flex items-end gap-3 mt-1.5">
        <p className="text-[42px] leading-[48px] font-extrabold num tracking-tight">{inr(portfolio.value)}</p>
        <p className={`pb-1.5 text-[16px] font-extrabold num flex items-center gap-1 ${move.cls}`}>
          {move.glyph ? <span aria-hidden="true">{move.glyph}</span> : null}
          {pct(portfolio.change_pct, 2)}
          <span className="text-[13px] font-semibold text-muted">{moveWords}</span>
        </p>
      </div>
      <p className="text-[13px] text-muted font-medium">
        {t("portfolio.startedWith", { amount: inr(portfolio.start_value) })}
        {stale ? <span className="ml-2 font-bold text-skep-deep">{t("portfolio.stale")}</span> : null}
      </p>
      <dl className="mt-auto text-[13.5px]">
        <Row label={t("portfolio.niftySince")}>
          <NiftyLine portfolio={portfolio} />
        </Row>
        <Row label={t("portfolio.sharpe")}>
          <SharpeCell sharpe={portfolio.sharpe} readyIn={portfolio.sharpe_ready_in_days} />
        </Row>
        <Row label={t("portfolio.cash")}>
          {pct(portfolio.cash_pct, 0, false)}{" "}
          <span className="text-muted font-semibold">· {inr((portfolio.value * portfolio.cash_pct) / 100)}</span>
        </Row>
      </dl>
    </>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 h-[27px] border-t border-line">
      <dt className="font-semibold text-wait-deep whitespace-nowrap">{label}</dt>
      <dd className="font-bold num flex items-center gap-2 whitespace-nowrap">{children}</dd>
    </div>
  );
}

function NiftyLine({ portfolio }: { portfolio: Portfolio }) {
  const { t } = useLang();
  const nifty = MOVE[direction(portfolio.nifty_change_pct)];
  const gap = vsNifty(portfolio.change_pct, portfolio.nifty_change_pct);
  const pts = Math.abs(gap).toFixed(2);
  const words = gap === 0 ? t("portfolio.level") : t(gap > 0 ? "portfolio.ahead" : "portfolio.behind", { pts });
  return (
    <>
      <span className={nifty.cls}>
        {nifty.glyph ? <span aria-hidden="true">{nifty.glyph} </span> : null}
        {pct(portfolio.nifty_change_pct, 2)}
      </span>
      <span className="text-muted font-semibold">· {words}</span>
    </>
  );
}

/** README rule 1: with `sharpe: null` only the progress towards 20 days shows, never a number. */
function SharpeCell({ sharpe, readyIn }: { sharpe: number | null; readyIn: number }) {
  const { t } = useLang();
  if (sharpe !== null) return <>{sharpe.toFixed(2)}</>;
  const done = sharpeDaysDone(readyIn);
  return (
    <>
      {t("portfolio.sharpeNeeds")}
      <span className="meter w-[52px] !h-[6px]" aria-hidden="true">
        <span className="bg-dost" style={{ width: `${String((done / SHARPE_DAYS) * 100)}%` }} />
      </span>
      <span className="text-muted font-semibold">{t("portfolio.sharpeOf", { n: done })}</span>
    </>
  );
}
