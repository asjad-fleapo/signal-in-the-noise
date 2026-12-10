import { useState } from "react";
import { Link } from "react-router";
import { LiveTag } from "@/components/ui/BacktestTag";
import { useLang } from "@/i18n";
import { pct } from "@/lib/format";
import type { Holding, PendingTrade } from "@/types";
import { MAX_ROWS, collapseHoldings, direction, sortHoldings } from "./bookModel";
import QueuedTrades, { LINE_ROWS } from "./QueuedTrades";

/** 10% of the book draws a 40px bar (spec 15 Logic 4), capped so a large cash row never widens the table. */
const PX_PER_PT = 4;
const MAX_BAR = 80;

interface Props {
  holdings: Holding[];
  /** Paper trades waiting for their fill close: the table itself shows filled weights only. */
  queued: readonly PendingTrade[];
  cashPct: number;
  /** Today's change by ticker, from the latest forecasts; empty when they could not load. */
  dayChange: Readonly<Record<string, number>>;
  /** The position limit is close: the largest holding gets an amber bar. */
  positionNear: boolean;
}

const TH =
  "text-[11px] font-extrabold uppercase tracking-[.06em] text-muted text-left px-2 h-6 border-b border-line whitespace-nowrap";
const TD = "px-2 h-[22px] border-b border-[#F4EEE4] whitespace-nowrap";

/**
 * What the practice book holds (spec 15 §3.4): a real table, largest first, the top nine then one summary row,
 * cash always last. A stock name opens that stock's research; "Show all" expands the table in place.
 */
export default function HoldingsTable({ holdings, queued, cashPct, dayChange, positionNear }: Props) {
  const { t } = useLang();
  const [expanded, setExpanded] = useState(false);
  // The waiting line takes the room of a few rows, so fewer holdings show and cash stays in view at 1440×900.
  const maxRows = queued.length > 0 ? MAX_ROWS - LINE_ROWS : MAX_ROWS;
  const { rows, rest } = expanded
    ? { rows: sortHoldings(holdings), rest: null }
    : collapseHoldings(holdings, dayChange, maxRows);
  const largest = rows[0]?.ticker;
  const canExpand = holdings.length > maxRows;
  return (
    <section className="card px-[14px] pt-3 pb-2 flex flex-col min-h-0 min-w-0" aria-label={t("portfolio.holdTitle")}>
      <div className="flex items-center justify-between gap-2 h-[26px] px-2 flex-none">
        <h2 className="text-[15px] font-extrabold flex items-center gap-2 whitespace-nowrap">
          <LiveTag />
          {t("portfolio.holdTitle")}
        </h2>
        <p className="text-[12.5px] font-semibold text-muted truncate">
          {t("portfolio.holdNote")}
          {canExpand ? (
            <>
              {" · "}
              <button
                type="button"
                className="text-dost font-bold"
                aria-expanded={expanded}
                onClick={() => {
                  setExpanded((e) => !e);
                }}
              >
                {expanded ? t("portfolio.showFewer") : t("portfolio.showAll", { n: holdings.length })}
              </button>
            </>
          ) : null}
        </p>
      </div>
      <QueuedTrades queued={queued} />
      <div className={`mt-1 min-h-0 ${expanded || queued.length > 0 ? "overflow-y-auto" : ""}`}>
        <table className="w-full border-collapse text-[13px] num">
          <thead>
            <tr>
              <th scope="col" className={TH}>
                {t("portfolio.colStock")}
              </th>
              <th scope="col" className={TH}>
                {t("portfolio.colSector")}
              </th>
              <th scope="col" className={TH}>
                {t("portfolio.colShare")}
              </th>
              <th scope="col" className={`${TH} !text-right`}>
                {t("portfolio.colChance")}
              </th>
              <th scope="col" className={`${TH} !text-right`}>
                {t("portfolio.colToday")}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((h) => (
              <HoldingRow
                key={h.ticker}
                holding={h}
                change={dayChange[h.ticker]}
                largest={h.ticker === largest}
                amber={positionNear && h.ticker === largest}
              />
            ))}
            {rest ? (
              <tr>
                <td className={TD}>
                  <b>{t("portfolio.smaller", { n: rest.count })}</b>
                </td>
                <td className={`${TD} text-muted`}>{t("portfolio.smallerSub", { n: rest.count })}</td>
                <td className={TD}>
                  <Bar weight={rest.weight} cls="bg-[#B9B4F5]" />
                  <b className="ml-1.5">{pct(rest.weight, 1, false)}</b>
                </td>
                <td className={`${TD} text-right text-muted`}>
                  {t("portfolio.chanceRange", { min: rest.minChance, max: rest.maxChance })}
                </td>
                <td className={`${TD} text-right`}>
                  <Change value={rest.dayChange ?? undefined} />
                </td>
              </tr>
            ) : null}
            <tr>
              <td className={`${TD} border-b-0`}>
                <b>{t("portfolio.cashRow")}</b>
              </td>
              <td className={`${TD} border-b-0 text-muted`}>{t("portfolio.notInvested")}</td>
              <td className={`${TD} border-b-0`}>
                <Bar weight={cashPct} cls="bg-wait" />
                <b className="ml-1.5">{pct(cashPct, 1, false)}</b>
              </td>
              <td className={`${TD} border-b-0 text-right text-muted`}>{t("portfolio.noForecast")}</td>
              <td className={`${TD} border-b-0 text-right text-muted`}>{pct(0, 1, false)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}

function HoldingRow({
  holding,
  change,
  largest,
  amber,
}: {
  holding: Holding;
  change: number | undefined;
  largest: boolean;
  amber: boolean;
}) {
  const { t } = useLang();
  return (
    <tr className="relative hover:bg-dost-soft/60">
      <td className={TD}>
        <Link
          to={`/research/${encodeURIComponent(holding.ticker)}`}
          className="font-bold after:absolute after:inset-0 after:content-['']"
          aria-label={t("portfolio.openResearch", { name: holding.name })}
        >
          {holding.name}
        </Link>
      </td>
      <td className={TD}>{holding.sector}</td>
      <td className={TD}>
        <Bar weight={holding.weight_pct} cls={amber ? "bg-skep" : "bg-dost"} />
        <b className="ml-1.5">{pct(holding.weight_pct, 1, false)}</b>
        {largest ? <span className="ml-1 text-[11.5px] font-bold text-skep-deep">{t("portfolio.largest")}</span> : null}
      </td>
      <td className={`${TD} text-right font-bold`}>{Math.round(holding.p_yes)}</td>
      <td className={`${TD} text-right`}>
        <Change value={change} />
      </td>
    </tr>
  );
}

function Bar({ weight, cls }: { weight: number; cls: string }) {
  return (
    <span
      className={`inline-block h-2 rounded-full align-middle ${cls}`}
      style={{ width: `${String(Math.min(MAX_BAR, Math.max(2, weight * PX_PER_PT)))}px` }}
      aria-hidden="true"
    />
  );
}

/** A day change with a triangle and a sign (never colour alone); "n/a" when the forecasts did not load. */
function Change({ value }: { value: number | undefined }) {
  const { t } = useLang();
  if (value === undefined) return <span className="text-muted">{t("portfolio.notAvailable")}</span>;
  const dir = direction(value);
  const cls = dir === "up" ? "text-bull-deep" : dir === "down" ? "text-bear-deep" : "text-muted";
  const glyph = dir === "up" ? "▲ " : dir === "down" ? "▼ " : "";
  return (
    <span className={`font-bold ${cls}`}>
      {glyph ? <span aria-hidden="true">{glyph}</span> : null}
      {pct(value, 1)}
    </span>
  );
}
