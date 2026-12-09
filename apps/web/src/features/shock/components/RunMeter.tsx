import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { Cost } from "@/types";
import { SLOW_RUN_S } from "./constants";
import { clock, costInr } from "./format";

interface Props {
  seconds: number;
  cost: Cost | null;
  running: boolean;
}

/** Time and cost so far, counting up live. The timer is `role="timer"`, so it is not announced every second. */
export default function RunMeter({ seconds, cost, running }: Props) {
  const { t } = useLang();
  const slow = running && seconds > SLOW_RUN_S;
  return (
    <div className="grid grid-cols-2 gap-3">
      <div
        className="card p-3.5"
        role="timer"
        aria-label={t("shock.timerAria", { m: Math.floor(seconds / 60), s: Math.floor(seconds % 60) })}
      >
        <p className="text-[13px] font-extrabold text-muted flex items-center gap-1.5">
          <Icon id="i-clock" className="w-4 h-4" />
          {t("shock.timeSoFar")}
        </p>
        <p className="mt-1 text-[40px] font-extrabold leading-none num">{clock(seconds)}</p>
        <p className={`mt-1.5 text-[13px] font-semibold ${slow ? "text-skep-deep" : "text-muted"}`}>
          {slow ? t("shock.slow") : t("shock.usually")}
        </p>
      </div>
      <div className="card p-3.5">
        <p className="text-[13px] font-extrabold text-muted flex items-center gap-1.5">
          <Icon id="i-rupee" className="w-4 h-4" />
          {t("shock.costSoFar")}
        </p>
        <p className="mt-1 text-[40px] font-extrabold leading-none num">{costInr(cost?.inr ?? 0)}</p>
        <p className="mt-1.5 text-[13px] font-bold num">
          {t("shock.calls", { n: cost?.llm_calls ?? 0 })}{" "}
          <span className="text-muted font-semibold">{t("shock.soFar")}</span>
        </p>
      </div>
    </div>
  );
}
