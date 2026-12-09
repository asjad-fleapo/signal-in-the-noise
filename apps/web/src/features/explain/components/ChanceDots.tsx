import { Link } from "react-router";
import BacktestTag from "@/components/ui/BacktestTag";
import DotGrid from "@/components/ui/DotGrid";
import { useLang } from "@/i18n";
import { clampChance, dateLong, opposite } from "@/lib/format";
import type { Research } from "@/types";

interface Props {
  pYes: number;
  /** Previous chance after a shock: the lost dots are ringed. */
  was?: number;
  band: [number, number] | null;
  calibration: Research["calibration_note"] | null;
  /** ISO date live forecasts start resolving ("2027-01-06"). */
  resolvesOn: string | null;
}

/** "The chance, as 100 dots": both chances in numbers and words, the band, and the BACKTEST calibration line. */
export default function ChanceDots({ pYes, was, band, calibration, resolvesOn }: Props) {
  const { t, lang } = useLang();
  const p = clampChance(pYes);
  const q = opposite(pYes);

  return (
    <section className="card px-[18px] py-4 flex-none" aria-labelledby="explain-dots-title">
      <h2 id="explain-dots-title" className="text-[15px] font-extrabold leading-[22px]">
        {t("explain.dotsTitle")}
      </h2>
      <div className="flex gap-4 mt-2.5">
        <div className="flex-none">
          <DotGrid p={p} was={was} size={19} gap={5} />
        </div>
        <div className="flex flex-col">
          <p className="text-[52px] leading-[52px] font-extrabold num text-dost">{p}</p>
          <p className="text-[13.5px] font-bold leading-snug mt-1">{t("explain.dotsYes")}</p>
          <p className="text-[30px] leading-[34px] font-extrabold num text-wait-deep mt-4">{q}</p>
          <p className="text-[13.5px] font-bold leading-snug text-wait-deep">{t("explain.dotsNo")}</p>
          {band ? (
            <p className="mt-auto text-[12.5px] font-semibold text-muted leading-snug">
              {t("explain.range")}
              <br />
              <b className="text-ink num text-[14px]">{t("explain.rangeValue", { lo: band[0], hi: band[1] })}</b>
            </p>
          ) : null}
        </div>
      </div>
      <p className="mt-2.5 text-[14px] font-extrabold leading-[22px] whitespace-nowrap">
        {t("explain.dotsLine", { p })} <span className="text-muted">·</span>{" "}
        <span className="text-wait-deep">{t("explain.dotsLineNo", { q })}</span>
      </p>
      {calibration ? (
        <p className="mt-2 text-[12.5px] leading-[18px] font-medium text-wait-deep">
          <Link to="/report-card" className="inline-block align-middle">
            <BacktestTag />
          </Link>{" "}
          {t("explain.calibration", { bucket: calibration.bucket, pct: calibration.happened_pct, n: calibration.n })}
          {resolvesOn ? ` ${t("explain.liveFrom", { date: dateLong(resolvesOn, lang) })}` : null}
        </p>
      ) : null}
    </section>
  );
}
