import { Link } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { dateLong, duration, inr } from "@/lib/format";
import type { Run } from "@/types";
import CardError from "./CardError";
import { istClock } from "./homeModel";
import type { ActiveRun } from "./useRun";

interface Props {
  /** The last finished (done or partial) full run. */
  run: Run | null;
  failed: boolean;
  loading: boolean;
  /** A run this page started or found running; replaces the summary with progress. */
  active: ActiveRun | null;
  /** Show the "Run again" button at all (`?admin=1`, spec 02 §10 shortcut). */
  showRunAgain: boolean;
  /** False while offline or while a run is going. */
  canRun: boolean;
  onRunAgain: () => void;
  onRetry: () => void;
}

/** "Run #7 done · 15:30 IST", its size, calls, cost and time, and the run's progress while one is going. */
export default function LastRunCard({
  run,
  failed,
  loading,
  active,
  showRunAgain,
  canRun,
  onRunAgain,
  onRetry,
}: Props) {
  const { t, lang } = useLang();
  const runAgain = showRunAgain ? (
    <button
      type="button"
      className="ml-auto btn-sec h-8 px-3 !rounded-xl text-[13px] flex items-center gap-1.5 flex-none"
      onClick={onRunAgain}
      disabled={!canRun || active !== null}
    >
      <Icon id="i-refresh" className="w-3.5 h-3.5" />
      {t("home.runAgain")}
    </button>
  ) : null;

  let head: string;
  let dot = "bg-bull";
  let lines: string[] = [];
  if (active) {
    dot = "bg-coral animate-pulse motion-reduce:animate-none";
    head =
      active.id === null
        ? t("home.runStarting")
        : t("home.runRunning", { id: active.id, done: active.done, total: active.total });
    if (active.inr !== null) lines = [t("home.runCost", { inr: inr(active.inr) })];
  } else if (run) {
    const time = istClock(run.committed_at ?? run.started_at);
    head =
      run.status === "partial" ? t("home.runPartial", { id: run.id, time }) : t("home.runDone", { id: run.id, time });
    if (run.status === "partial") dot = "bg-skep";
    lines = [
      t("home.runStats", {
        done: run.stocks_done,
        total: run.stocks_total,
        calls: run.cost.llm_calls,
        inr: inr(run.cost.inr),
        time: duration(run.cost.seconds, lang),
      }),
    ];
  } else {
    dot = "bg-line";
    head = t("home.lastRun");
  }

  return (
    <section className="card px-4 py-2.5" aria-label={t("home.lastRun")} aria-busy={active ? true : undefined}>
      <div className="flex items-center gap-2">
        <span className={`w-2.5 h-2.5 rounded-full flex-none ${dot}`} aria-hidden="true" />
        <h2 className="text-[15px] font-extrabold num" aria-live={active ? "polite" : undefined}>
          {head}
        </h2>
        {runAgain}
      </div>
      {!active && !run ? (
        <div className="mt-1.5">
          {failed ? (
            <CardError message={t("home.runError")} onRetry={onRetry} />
          ) : loading ? (
            <Skeleton w="100%" h={36} />
          ) : (
            <p className="text-[13px] text-muted font-medium">{t("home.runNone")}</p>
          )}
        </div>
      ) : null}
      {lines.map((line) => (
        <p key={line} className="mt-1 text-[13px] text-muted font-medium num">
          {line}
        </p>
      ))}
      <p className="text-[13px] text-muted font-medium num">
        {run && !active ? `${t("home.runChecked", { date: dateLong(run.resolves_on, lang) })} ` : null}
        <Link to="/behind" className="text-dost font-bold">
          {t("home.behind")}
        </Link>
      </p>
    </section>
  );
}
