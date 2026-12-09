import Skeleton from "@/components/ui/Skeleton";
import StateCard from "@/components/ui/StateCard";
import type { ApiState } from "@/hooks/useApi";
import type { StateKind } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import type { ForecastsResponse } from "@/types";
import { istClock, notReadyTickers, rankRows } from "./homeModel";
import RankedTable from "./RankedTable";
import type { ActiveRun } from "./useRun";

/** Rows drawn while the list loads: the collapsed view's 8 rows plus the middle row. */
const SKELETON_ROWS = 9;
const NO_RUN_CODE = "no_run_yet";

interface Props {
  forecasts: ApiState<ForecastsResponse>;
  /** `?state=` forced in dev (empty / loading / error), else null. */
  forced: StateKind | null;
  active: ActiveRun | null;
  /** False while offline: no button that starts a run. */
  canRun: boolean;
  onStart: (tickers?: string[]) => void;
}

/**
 * The left column's main card in each state of spec 20: loading skeleton, no run yet (with "Start today's run"),
 * the first run in progress, an error with "Try again", or the ranked table (with chips and the partial banner).
 */
export default function ChancesPanel({ forecasts, forced, active, canRun, onStart }: Props) {
  const { t } = useLang();
  const { data, status, error, fromCache, asOf, refetch } = forecasts;
  const noRun = forced === "empty" || error?.code === NO_RUN_CODE || data?.forecasts.length === 0;

  if (forced === "loading" || (status === "loading" && !data && !noRun)) return <TableSkeleton />;

  if (noRun && active) {
    return (
      <div className="mt-4">
        <StateCard
          kind="loading"
          title={t("home.reading", { done: active.done, total: active.total })}
          progress={{ done: active.done, total: active.total }}
        />
      </div>
    );
  }
  if (noRun) {
    return (
      <div className="mt-4">
        <StateCard
          kind="empty"
          title={t("home.emptyTitle")}
          body={t("home.emptyBody")}
          action={
            canRun
              ? {
                  label: t("home.startRun"),
                  icon: "play",
                  onClick: () => {
                    onStart();
                  },
                }
              : undefined
          }
        />
      </div>
    );
  }
  if (forced === "error" || !data) {
    return (
      <div className="mt-4">
        <StateCard
          kind="error"
          title={t("home.forecastsError")}
          code={error?.code}
          action={{ label: t("home.tryAgain"), icon: "refresh", onClick: refetch }}
        />
      </div>
    );
  }

  const rows = rankRows(data.forecasts, data.run);
  const waiting = notReadyTickers(rows);
  const chips: string[] = [];
  if (active) chips.push(t("home.fromRun", { id: data.run.id }));
  if (data.run.status === "partial") {
    chips.push(t("home.doneCount", { done: rows.length - waiting.length, total: rows.length }));
  }
  if (fromCache && asOf) chips.push(t("home.asOf", { time: istClock(asOf) }));

  const names = rows.filter((r) => !r.ready).map((r) => r.forecast.name);
  const banner =
    waiting.length > 0 ? (
      <div className="mt-2">
        <StateCard
          kind="error"
          size="inline"
          title={t("home.partial", { names: names.join(", "), n: rows.length - waiting.length })}
          action={
            canRun && !active
              ? {
                  label: t("home.retry"),
                  icon: "refresh",
                  onClick: () => {
                    onStart(waiting);
                  },
                }
              : undefined
          }
        />
      </div>
    ) : undefined;

  return <RankedTable rows={rows} run={data.run} chips={chips} banner={banner} />;
}

function TableSkeleton() {
  const { t } = useLang();
  return (
    <section className="card mt-4 p-5" aria-busy="true" aria-label={t("page.home")}>
      <Skeleton w={320} h={22} />
      <Skeleton w={460} h={14} className="mt-2" decorative />
      <div className="mt-4 space-y-3">
        {Array.from({ length: SKELETON_ROWS }, (_, i) => (
          <Skeleton key={i} w="100%" h={32} decorative />
        ))}
      </div>
    </section>
  );
}
