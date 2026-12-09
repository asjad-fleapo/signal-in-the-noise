import { useLang } from "@/i18n";
import type { Cost, ShockResult } from "@/types";
import { costInr } from "../format";
import { runTime, stoppedStep } from "./resultModel";

interface Props {
  result: ShockResult;
  /** Cost of the last full run, for the "a full run is …" comparison; null until known. */
  fullRun: Cost | null;
  /** UI name of the step the check stopped at ("Is it real?"). */
  stepName: string | null;
}

/** "₹0" when nothing was spent (the scanner stop); "₹0.60" and "₹9.40" otherwise. */
function rupees(n: number): string {
  return n === 0 ? "₹0" : costInr(n);
}

/** Column 2 foot: the measured calls · ₹ · seconds of this check, and why it cost so little. */
export default function CostCard({ result, fullRun, stepName }: Props) {
  const { t } = useLang();
  const { cost } = result;
  const stopped = stoppedStep(result);
  const failed = result.status === "failed";
  const note = failed
    ? t("shockResult.costFailedNote")
    : stopped !== null && stepName
      ? result.stopped_at === "scan"
        ? t("shockResult.costScanNote", { step: stepName })
        : t("shockResult.costStoppedNote", { step: stepName, n: result.ledger_rows_written })
      : fullRun
        ? t("shockResult.costFull", { calls: fullRun.llm_calls, inr: rupees(fullRun.inr) })
        : t("shockResult.costPartial");
  const tiles = [
    {
      value: String(cost.llm_calls),
      label: result.stopped_at === "scan" ? t("shockResult.tileLlmCalls") : t("shockResult.tileCalls"),
    },
    { value: rupees(cost.inr), label: t("shockResult.tileCost") },
    stopped !== null && !failed
      ? { value: t("shockResult.tileStep", { n: stopped }), label: t("shockResult.tileStopped") }
      : { value: runTime(cost.seconds, t), label: t("shockResult.tileTime") },
  ];
  return (
    <section className="card !rounded-[22px] px-4 py-3 flex-none" aria-labelledby="shock-cost">
      <h3 id="shock-cost" className="text-[14px] font-extrabold">
        {stopped === null && !failed ? t("shockResult.costChanged") : t("shockResult.costStopped")}
      </h3>
      <dl className="mt-2 grid grid-cols-3 gap-2">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-2xl bg-mist px-2.5 py-1.5 flex flex-col-reverse">
            <dt className="text-[12.5px] font-semibold text-muted">{tile.label}</dt>
            <dd className="text-[22px] font-extrabold num leading-tight whitespace-nowrap">{tile.value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-1.5 text-[13px] font-semibold text-muted leading-snug">{note}</p>
    </section>
  );
}
