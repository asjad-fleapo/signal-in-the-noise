import { Link } from "react-router";
import BacktestTag from "@/components/ui/BacktestTag";
import DotGrid, { DotChange } from "@/components/ui/DotGrid";
import GuardrailLine from "@/components/ui/GuardrailLine";
import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import { clampChance, dateLong, opposite } from "@/lib/format";
import type { Calibration, Forecast, Research } from "@/types";
import BandTile from "./BandTile";

interface Props {
  forecast: Forecast;
  calibrationNote: Research["calibration_note"];
  /** The backtest summary; null hides the Brier line only (spec 04 §6). */
  calibration: Calibration | null;
}

/** Fewer past cases than this and the bucket says nothing useful yet (spec 04 Logic 5). */
const MIN_CASES = 30;
/** The resolution date inside the ledger question "Beats NIFTY 50 by 6 Jan 2027?". */
const BY_DATE = /\bby (\d{1,2} \w+ \d{4})\??$/;

/** The committed chance: dots, the number with its opposite, the range, the BACKTEST check and the guardrail. */
export default function ChancePanel({ forecast, calibrationNote, calibration }: Props) {
  const { t, lang } = useLang();
  const yes = clampChance(forecast.p_yes);
  const was = forecast.version > 1 && forecast.prev ? clampChance(forecast.prev.p_yes) : undefined;
  const by = BY_DATE.exec(forecast.question)?.[1];
  const month = (iso: string) => dateLong(iso, lang).split(" ").slice(1).join(" ");
  return (
    <section className="card p-5" aria-labelledby="chance-title">
      <h2 id="chance-title" className="text-[12px] font-extrabold uppercase tracking-[.08em] text-dost-deep">
        {by ? t("research.chanceEyebrow", { date: by }) : t("research.chanceEyebrowPlain")}
      </h2>
      <div className="mt-3 flex gap-5 items-center">
        <div className="flex-none">
          <DotGrid p={yes} was={was} size={12} gap={4} />
        </div>
        <div className="min-w-0">
          <p className="flex items-baseline gap-2 flex-wrap">
            {was !== undefined && <s className="text-[28px] font-extrabold num text-muted">{was}</s>}
            <span className="text-[64px] font-extrabold num leading-none text-dost" data-testid="big-number">
              {yes}
            </span>
            <span className="text-[16px] font-bold text-muted">{kit("outOf", lang)}</span>
          </p>
          {was !== undefined && (
            <div className="mt-1 flex items-center gap-2">
              <DotChange was={was} now={yes} />
              {forecast.reason && (
                <Link
                  to="/shock"
                  className="rounded-full bg-coral-soft text-coral-deep text-[11.5px] font-bold px-2 py-0.5"
                >
                  {t("research.revised", { version: forecast.version, reason: forecast.reason })}
                </Link>
              )}
            </div>
          )}
          <p className="mt-2 text-[15.5px] leading-snug font-medium">
            {t("research.chanceSentence", { yes })} <b>{t("research.chanceOpposite", { no: opposite(yes) })}</b>
          </p>
        </div>
      </div>
      <div className="mt-3.5 grid grid-cols-2 gap-3">
        <BandTile band={forecast.band} p={yes} />
        <div className="rounded-2xl bg-cream border border-line p-3">
          <p className="text-[12.5px] font-bold text-muted flex items-center gap-1.5">
            <BacktestTag />
            {t("research.pastCheck")}
          </p>
          <p className="mt-1 text-[13px] font-semibold leading-snug">
            {calibrationNote.n < MIN_CASES
              ? t("research.pastCheckFew")
              : t("research.pastCheckLine", {
                  bucket: calibrationNote.bucket,
                  pct: Math.round(calibrationNote.happened_pct),
                  n: calibrationNote.n,
                })}
          </p>
        </div>
      </div>
      {calibration && (
        <p className="mt-2.5 text-[11.5px] text-muted font-medium leading-snug" data-testid="brier-line">
          <BacktestTag />{" "}
          {t("research.brierLine", {
            brier: calibration.brier.toFixed(3),
            base: calibration.brier_baseline.toFixed(3),
            from: month(calibration.from),
            to: month(calibration.to),
            date: dateLong(calibration.live_resolves_from, lang),
          })}
        </p>
      )}
      <GuardrailLine className="mt-2" />
    </section>
  );
}
