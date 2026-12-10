import { useCallback } from "react";
import { useLocation } from "react-router";
import { useShellData } from "@/components/shell/ShellData";
import Toast from "@/components/ui/Toast";
import { useApi } from "@/hooks/useApi";
import { useAppStateContext } from "@/hooks/useAppState";
import type { FeedResponse, ForecastsResponse, Portfolio, Run } from "@/types";
import ChancesPanel from "./components/ChancesPanel";
import FakesCaughtCard from "./components/FakesCaughtCard";
import HomeHeader from "./components/HomeHeader";
import LastRunCard from "./components/LastRunCard";
import MoodCard from "./components/MoodCard";
import PortfolioMini from "./components/PortfolioMini";
import RunConfirm from "./components/RunConfirm";
import { useRun } from "./components/useRun";

export const FORECASTS_PATH = "/api/forecasts?run=latest&sort=p_desc";
export const FEED_PATH = "/api/feed?trust=rejected,injection&limit=2";
export const PORTFOLIO_PATH = "/api/portfolio";
export const LATEST_RUN_PATH = "/api/runs/latest";
export const RUNS_PATH = "/api/runs?limit=10";
const NO_RUN_CODE = "no_run_yet";
/** The universe size, used before the first run has listed its stocks. */
const UNIVERSE = 40;

/**
 * Home (spec 02): every one of the 40 chances ranked, the fakes caught today, the practice portfolio and the
 * last run. Each card loads on its own, so one failing endpoint never blanks the page.
 */
export default function Home() {
  const app = useAppStateContext();
  const { market, refreshShell } = useShellData();
  const { search } = useLocation();
  const admin = new URLSearchParams(search).get("admin") === "1";

  const forecasts = useApi<ForecastsResponse>(FORECASTS_PATH);
  const feed = useApi<FeedResponse>(FEED_PATH);
  const portfolio = useApi<Portfolio>(PORTFOLIO_PATH);
  const latest = useApi<Run>(LATEST_RUN_PATH);
  const runs = useApi<{ runs: Run[] }>(RUNS_PATH);

  const refetchForecasts = forecasts.refetch;
  const refetchFeed = feed.refetch;
  const refetchPortfolio = portfolio.refetch;
  const refetchLatest = latest.refetch;
  const refetchRuns = runs.refetch;
  const onFinished = useCallback(() => {
    refetchForecasts();
    refetchFeed();
    refetchPortfolio();
    refetchLatest();
    refetchRuns();
    refreshShell();
  }, [refetchForecasts, refetchFeed, refetchPortfolio, refetchLatest, refetchRuns, refreshShell]);

  const running =
    runs.data?.runs.find((r) => r.kind === "full" && (r.status === "running" || r.status === "queued")) ?? null;
  const listed = forecasts.data?.forecasts.length ?? 0;
  const total = listed > 0 ? listed : UNIVERSE;
  const run = useRun({ running, total, onFinished, onBusy: refetchRuns });
  // The forecasts' own run stands in until GET /api/runs/latest answers.
  const lastRun = latest.data ?? forecasts.data?.run ?? null;
  const canRun = !app.offline && run.active === null;
  // A run spends paid AI calls and needs the owner's key (issue #70), so the start and retry buttons only
  // show in admin mode (`?admin=1`); everyone else sees the latest run.
  const canStart = canRun && admin;
  // 404 `no_run_yet` is the empty state, not a failure.
  const noRunYet = forecasts.error?.code === NO_RUN_CODE;

  return (
    <div>
      <HomeHeader market={market.data} />
      <div className="mt-4 grid grid-cols-[minmax(0,1fr)_400px] gap-5 items-start">
        <div className="min-w-0">
          <MoodCard market={market.data} failed={market.error !== null} stale={app.stale} />
          <ChancesPanel
            forecasts={forecasts}
            forced={app.forced}
            active={run.active}
            canRun={canStart}
            onStart={run.ask}
          />
        </div>
        <div className="space-y-3 min-w-0">
          <FakesCaughtCard
            feed={feed.data}
            failed={feed.status === "error"}
            forecasts={forecasts.data?.forecasts ?? []}
            onRetry={refetchFeed}
          />
          <PortfolioMini portfolio={portfolio.data} failed={portfolio.status === "error"} onRetry={refetchPortfolio} />
          <LastRunCard
            run={lastRun}
            failed={latest.status === "error" && forecasts.status === "error" && !noRunYet}
            loading={latest.status === "loading" || forecasts.status === "loading"}
            active={run.active}
            showRunAgain={admin}
            canRun={canRun}
            onRunAgain={() => {
              run.ask();
            }}
            onRetry={() => {
              refetchLatest();
              refetchForecasts();
            }}
          />
        </div>
      </div>
      <RunConfirm pending={run.pending} lastRun={lastRun} total={total} onCancel={run.cancel} onConfirm={run.confirm} />
      {run.toast ? <Toast message={run.toast.message} tone={run.toast.tone} onDismiss={run.dismissToast} /> : null}
    </div>
  );
}
