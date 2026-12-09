import { Link } from "react-router";
import { useLang } from "@/i18n";
import { num, pct } from "@/lib/format";
import type { Portfolio, StressResult } from "@/types";
import { worstTable } from "./stressModel";

/** A cost of 1 point draws a 40px bar (−0.65 → 26px in the frame), capped so the column never overflows. */
const PX_PER_PT = 40;
const MAX_BAR = 60;
const TH = "pb-1 font-extrabold";

interface Props {
  result: StressResult;
  portfolio: Pick<Portfolio, "holdings" | "cash_pct">;
}

/**
 * Hardest-hit holdings (spec 16 Logic 6): the API's worst three with their cost in points, then the other stocks,
 * then cash. The last row repeats the whole-book move, so the column visibly adds up.
 */
export default function WorstHit({ result, portfolio }: Props) {
  const { t } = useLang();
  const table = worstTable(result, portfolio);
  return (
    <table className="w-full text-[13.5px] num mt-1.5">
      <thead>
        <tr className="text-[11px] uppercase tracking-wider text-muted text-left">
          <th scope="col" className={TH}>
            {t("portfolio.colStock")}
          </th>
          <th scope="col" className={`${TH} text-right`}>
            {t("portfolio.colFalls")}
          </th>
          <th scope="col" className={`${TH} text-right`}>
            {t("portfolio.colCost")}
          </th>
        </tr>
      </thead>
      <tbody>
        {table.rows.map((r) => (
          <tr key={r.ticker} className="border-t border-line">
            <td className="py-[5px] font-bold whitespace-nowrap">
              <Link to={`/research/${encodeURIComponent(r.ticker)}`} className="hover:underline">
                {r.name}
              </Link>{" "}
              <span className="text-muted font-semibold text-[12px]">{pct(r.weight, 1, false)}</span>
            </td>
            <td className="text-right font-bold">{pct(r.pct)}</td>
            <td className="text-right whitespace-nowrap">
              <span
                className="inline-block h-2 rounded-full align-middle bg-bear"
                style={{ width: `${String(Math.min(MAX_BAR, Math.abs(r.cost) * PX_PER_PT))}px` }}
                aria-hidden="true"
              />{" "}
              <b>{num(r.cost)}</b>
            </td>
          </tr>
        ))}
        {table.other.count > 0 ? (
          <tr className="border-t border-line text-muted">
            <td className="py-[5px] font-semibold">{t("portfolio.otherN", { n: table.other.count })}</td>
            <td className="text-right font-semibold whitespace-nowrap">
              {table.other.avgPct !== null ? t("portfolio.avg", { pct: pct(table.other.avgPct) }) : ""}
            </td>
            <td className="text-right font-bold">{num(table.other.cost)}</td>
          </tr>
        ) : null}
        <tr className="border-t border-line text-muted">
          <td className="py-[5px] font-semibold">
            {t("portfolio.cashRow")} <span className="text-[12px]">{pct(table.cashPct, 0, false)}</span>
          </td>
          <td className="text-right font-semibold">{pct(0, 0, false)}</td>
          <td className="text-right font-bold">{num(0)}</td>
        </tr>
        <tr className="border-t-2 border-ink">
          <td className="py-[5px] font-extrabold">{t("portfolio.wholeBook")}</td>
          <td />
          <td className="text-right font-extrabold whitespace-nowrap">{t("portfolio.pts", { n: num(table.total) })}</td>
        </tr>
      </tbody>
    </table>
  );
}
