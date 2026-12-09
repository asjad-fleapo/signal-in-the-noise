import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import { clampChance, opposite } from "@/lib/format";
import type { Research } from "@/types";
import BacktestTag from "./BacktestTag";
import DotGrid, { DotChange } from "./DotGrid";
import GuardrailLine from "./GuardrailLine";

interface Props {
  /** Chance of beating the Nifty 50, 0–100. The opposite chance is always computed, never passed in. */
  p: number;
  /** Previous chance, after a revision. */
  was?: number;
  /** Honest range [low, high]. */
  band?: [number, number];
  /** Backtest calibration for this bucket; omitted or n = 0 reads "not run yet". */
  calibration?: Research["calibration_note"];
  compact?: boolean;
}

/** Number, a sentence with both chances, the range, the backtest line and the guardrail (spec 00 §3). */
export default function ChanceCard({ p, was, band, calibration, compact = false }: Props) {
  const { lang } = useLang();
  const yes = clampChance(p);
  const no = opposite(yes);
  const before = was === undefined ? undefined : clampChance(was);
  const outOf = <span className="text-[18px] text-muted font-bold">{kit("outOf", lang)}</span>;

  return (
    <div className={`card flex items-start ${compact ? "gap-4 p-3" : "gap-6 p-4"}`}>
      <DotGrid p={yes} was={before} size={compact ? 9 : 13} gap={compact ? 3 : 4} />
      <div className="flex-1 min-w-0">
        <p className={`${compact ? "text-[28px]" : "text-[44px]"} font-extrabold leading-none num text-dost`}>
          {lang === "hi" ? (
            <>
              {outOf} {yes}
            </>
          ) : (
            <>
              {yes} {outOf}
            </>
          )}
        </p>
        {before !== undefined && <DotChange was={before} now={yes} className="mt-1.5" />}
        <p className="mt-2 text-[15px] leading-snug font-medium">
          <b>{kit("inHundred", lang, { n: yes })}</b> {kit("chanceLead", lang)}{" "}
          <span className="text-muted">
            {kit("chanceOppPre", lang)}
            <b>{kit("inHundred", lang, { n: no })}</b>
            {kit("chanceOppPost", lang)}
          </span>
          {kit("fullStop", lang)}
        </p>
        <p className="mt-2 text-[12.5px] text-muted">
          {band && <>{kit("range", lang, { lo: band[0], hi: band[1] })} · </>}
          <BacktestTag />{" "}
          {calibration && calibration.n > 0
            ? kit("calibration", lang, {
                bucket: calibration.bucket,
                pct: calibration.happened_pct,
                n: calibration.n,
              })
            : kit("calibrationNone", lang)}
        </p>
        <GuardrailLine className="mt-2" />
      </div>
    </div>
  );
}
