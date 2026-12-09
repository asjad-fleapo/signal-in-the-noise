import { Link } from "react-router";
import { PaperTag } from "@/components/ui/BacktestTag";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { ShockResult } from "@/types";
import { POSITION_LIMIT_PCT, SECTOR_SCALE, positionFill, sectorFill } from "./resultModel";

interface Props {
  portfolio: ShockResult["portfolio"];
  /** Company name by ticker. */
  nameOf: (ticker: string) => string;
}

interface BarProps {
  label: string;
  from: number;
  to: number;
  limit: number;
  fromFill: number;
  toFill: number;
  /** Where the black limit mark sits, in % of the track; null for none. */
  mark: number | null;
}

/** Before (pale) and now (solid) on one track; coral only repeats "over the limit", which is also said in words. */
function DeltaBar({ label, from, to, limit, fromFill, toFill, mark }: BarProps) {
  const { t } = useLang();
  const over = to > limit;
  return (
    <div className="text-[13px] font-semibold">
      <p className="flex justify-between gap-2">
        <span className="truncate">{label}</span>
        <span className="num whitespace-nowrap" aria-hidden="true">
          <span className="text-muted">{from}%</span> → <b>{to}%</b>
        </span>
      </p>
      <div role="img" aria-label={t("shockResult.portMeterAria", { label, from, to, limit })} className="meter mt-1.5">
        <span className="bg-[#DAD6F6]" style={{ width: `${String(fromFill)}%` }} />
        <span
          className={`${over ? "bg-coral" : "bg-dost"} top-[2px]! bottom-[2px]!`}
          style={{ width: `${String(toFill)}%` }}
        />
        {mark !== null && <i className="lim" style={{ left: `${String(mark)}%` }} />}
      </div>
    </div>
  );
}

/** Practice portfolio after the shock: each re-sized position and sector share, before → now, against limits. */
export default function PortfolioDelta({ portfolio, nameOf }: Props) {
  const { t } = useLang();
  const over =
    portfolio !== null &&
    (portfolio.sector.some((s) => s.to_pct > s.limit_pct) ||
      portfolio.changes.some((c) => c.to_pct > POSITION_LIMIT_PCT));
  return (
    <Link
      to="/portfolio"
      className="card !rounded-[20px] p-3.5 flex flex-col gap-2 hover:border-dost"
      aria-labelledby="shock-port"
    >
      <span className="flex items-center justify-between gap-2">
        <span id="shock-port" className="text-[14px] font-extrabold">
          {t("shockResult.portTitle")}
        </span>
        <PaperTag />
      </span>
      {portfolio === null ? (
        <span className="text-[13.5px] font-semibold">{t("shockResult.portNone")}</span>
      ) : (
        <>
          {portfolio.changes.map((c) => (
            <DeltaBar
              key={c.ticker}
              label={t("shockResult.portPosition", { name: nameOf(c.ticker) })}
              from={c.from_pct}
              to={c.to_pct}
              limit={POSITION_LIMIT_PCT}
              fromFill={positionFill(c.from_pct)}
              toFill={positionFill(c.to_pct)}
              mark={null}
            />
          ))}
          {portfolio.sector.map((s) => (
            <DeltaBar
              key={s.name}
              label={t("shockResult.portSector", { name: s.name, limit: s.limit_pct })}
              from={s.from_pct}
              to={s.to_pct}
              limit={s.limit_pct}
              fromFill={sectorFill(s.from_pct, s.limit_pct)}
              toFill={sectorFill(s.to_pct, s.limit_pct)}
              mark={100 / SECTOR_SCALE}
            />
          ))}
          <span
            className={`text-[12.5px] font-bold flex items-center gap-1 ${over ? "text-bear-deep" : "text-bull-deep"}`}
          >
            <Icon id={over ? "i-warn" : "i-check"} className="w-3.5 h-3.5" />
            {over
              ? t("shockResult.portOver")
              : portfolio.stress_rerun
                ? t("shockResult.portOk")
                : t("shockResult.portOkNoStress")}
          </span>
        </>
      )}
    </Link>
  );
}
