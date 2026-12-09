import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { Run } from "@/types";
import { costInr } from "./format";

/** The last finished shock run's cost, or a dashed placeholder that says what will show (spec 10 §3). */
export default function LastRerunCost({ run }: { run: Run | null }) {
  const { t } = useLang();
  return (
    <div
      className={`min-h-[62px] rounded-[20px] px-4 py-2 flex items-center gap-3 ${
        run ? "card" : "border-2 border-dashed border-[#DAD6F6]"
      }`}
    >
      <span className="w-9 h-9 rounded-xl bg-mist text-wait-deep grid place-items-center flex-none">
        <Icon id="i-rupee" className="w-5 h-5" />
      </span>
      <div>
        <p className="text-[14px] font-extrabold">{t("shock.costTitle")}</p>
        <p className="text-[13px] text-muted font-semibold num">
          {run
            ? t("shock.costLine", {
                calls: run.cost.llm_calls,
                inr: costInr(run.cost.inr),
                s: Math.round(run.cost.seconds),
              })
            : t("shock.costNone")}
        </p>
      </div>
    </div>
  );
}
