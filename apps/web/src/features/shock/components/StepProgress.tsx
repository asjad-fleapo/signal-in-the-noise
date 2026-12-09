import { useLang } from "@/i18n";
import { type StepView, stepCounts } from "./deriveSteps";

const SEGMENT: Record<StepView["state"], string> = {
  pending: "bg-mist",
  active: "bg-dost animate-pulse",
  done: "bg-bull",
  fail: "bg-bear",
  warn: "bg-skep",
  skip: "bg-mist",
};

/** "Step 5 of 7 · 4 done · 1 running · 2 to go" over seven segments (spec 11 §3). */
export default function StepProgress({ steps }: { steps: StepView[] }) {
  const { t } = useLang();
  const c = stepCounts(steps);
  return (
    <div className="card p-3.5">
      <p className="flex items-center justify-between text-[14px] font-extrabold">
        <span>{t("shock.progress", { n: c.current })}</span>
        <span className="text-muted font-semibold text-[13px]">
          {t("shock.progressCounts", { done: c.done, running: c.running, toGo: c.toGo })}
        </span>
      </p>
      <div className="mt-2.5 grid grid-cols-7 gap-1.5" aria-hidden="true">
        {steps.map((s) => (
          <span key={s.key} data-state={s.state} className={`h-2.5 rounded-full ${SEGMENT[s.state]}`} />
        ))}
      </div>
    </div>
  );
}
