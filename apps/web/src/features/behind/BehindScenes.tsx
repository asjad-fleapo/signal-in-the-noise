import { type ReactNode, useCallback, useState } from "react";
import GuardrailLine from "@/components/ui/GuardrailLine";
import Modal from "@/components/ui/Modal";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import Toast from "@/components/ui/Toast";
import { type ApiState, useApi } from "@/hooks/useApi";
import { useLang } from "@/i18n";
import type { Cost, Run } from "@/types";
import AgentTimeline from "./components/AgentTimeline";
import DeclaredStack, { type ApiReach, type DeclaredHealth } from "./components/DeclaredStack";
import RunLog, { LOG_LINES } from "./components/RunLog";
import RunsTable from "./components/RunsTable";
import StatTile from "./components/StatTile";
import { fmtDuration, fmtInr, fmtTokens, fmtUsd, perStock } from "./components/format";
import { runningFull } from "./components/model";
import { stagesFor, tickersOf } from "./components/timeline";
import { useRunAgain } from "./components/useRunAgain";

/** 404 code before the first full run: an empty state, not a failure. */
const NO_RUN = "no_run_yet";
/** Stocks in a full run (the universe) until the API says otherwise. */
const FULL_RUN_STOCKS = 40;
/** The timeline opens on this stock when the run has it (spec 19 §5 rule 8). */
const DEFAULT_TICKER = "HDFCBANK";
const HEALTH_POLL_MS = 30_000;
const ZERO_COST: Cost = {
  llm_calls: 0,
  input_tokens: 0,
  output_tokens: 0,
  inr: 0,
  usd: 0,
  seconds: 0,
  cache_hit_pct: 0,
};
const nfIN = new Intl.NumberFormat("en-IN");

interface RunList {
  runs: Run[];
}

/** Up when the latest `/health` answered, down once it failed, checking before the first answer. */
function reachOf(health: ApiState<DeclaredHealth>): ApiReach {
  if (health.status === "ready") return "up";
  if (health.status === "error") return "down";
  if (health.failures > 0) return "down";
  return health.data !== null && !health.fromCache ? "up" : "checking";
}

/**
 * Behind the scenes (spec 19): what the latest run really cost (calls, tokens, ₹, time, cache hit), one stock's
 * path through the agents, the last runs including the shocks that cost nothing, and the declared model and data
 * sources. Every number comes from the runs API and `/health`; when one is missing the screen says "n/a".
 */
export default function BehindScenes() {
  const { t, lang } = useLang();
  const latest = useApi<Run>("/api/runs/latest");
  const list = useApi<RunList>("/api/runs?limit=10");
  const health = useApi<DeclaredHealth>("/health", { pollMs: HEALTH_POLL_MS, giveUpMs: Infinity });
  const noRun = latest.error?.code === NO_RUN;
  const run = noRun ? null : latest.data;
  const detail = useApi<Run>(run ? `/api/runs/${String(run.id)}` : null);
  const [picked, setPicked] = useState<string | null>(null);

  const { refetch: refetchLatest } = latest;
  const { refetch: refetchList } = list;
  const { refetch: refetchDetail } = detail;
  const refetchAll = useCallback(() => {
    refetchLatest();
    refetchList();
    refetchDetail();
  }, [refetchLatest, refetchList, refetchDetail]);

  const total = run?.stocks_total ?? FULL_RUN_STOCKS;
  const again = useRunAgain({
    running: runningFull(list.data?.runs ?? []),
    total,
    onFinished: refetchAll,
    onBusy: refetchList,
  });

  const reach = reachOf(health);
  const apiDown = reach === "down";
  const busy = again.starting || again.active !== null;
  const old = latest.fromCache || list.fromCache;

  const loadingRun = !noRun && run === null && latest.status !== "error";
  const runFailed = !noRun && run === null && latest.status === "error";
  const cost = again.active?.cost ?? run?.cost ?? (noRun ? ZERO_COST : null);
  const stocks = again.active?.total ?? run?.stocks_total ?? 0;
  const runId = again.active?.id ?? run?.id ?? null;
  const per = cost ? perStock(cost.inr, stocks) : null;
  /** A tile's figure: measured when there is a cost, "n/a" when the run could not be read, else loading. */
  const show = (fmt: (c: Cost) => ReactNode): ReactNode => {
    if (cost) return fmt(cost);
    return runFailed ? t("behind.na") : null;
  };

  let buttonLabel = noRun ? t("behind.runFirst") : t("behind.runAgain", { total });
  if (again.starting) buttonLabel = t("behind.starting");
  if (again.active) buttonLabel = t("behind.running", { done: again.active.done, total: again.active.total });

  const stages = detail.data?.stages ?? [];
  const tickers = tickersOf(stages);
  let ticker: string | null = tickers.at(0) ?? null;
  if (picked !== null && tickers.includes(picked)) ticker = picked;
  else if (tickers.includes(DEFAULT_TICKER)) ticker = DEFAULT_TICKER;
  const own = ticker === null ? [] : stagesFor(stages, ticker);
  const ownMs = own.reduce((m, s) => Math.max(m, s.started_ms + s.ms), 0);
  const ownCalls = own.reduce((sum, s) => sum + s.calls, 0);

  let timeline;
  if (noRun) {
    timeline = <StateCard kind="empty" title={t("behind.emptyTitle")} body={t("behind.emptyBody")} size="inline" />;
  } else if (run === null || (detail.data === null && detail.status !== "error")) {
    timeline = (
      <div className="mt-3 space-y-[6.5px]" data-testid="timeline-loading">
        {Array.from({ length: 7 }, (_, i) => (
          <Skeleton key={i} h={18} w={`${String(40 + i * 8)}%`} decorative={i > 0} />
        ))}
      </div>
    );
  } else if (detail.data === null) {
    timeline = (
      <StateCard
        kind="error"
        size="inline"
        title={t("behind.errorTitle")}
        body={t("behind.errorBody")}
        code={detail.error?.code}
        action={{ label: t("behind.retry"), onClick: refetchDetail, icon: "refresh" }}
        focusOnMount={false}
      />
    );
  } else if (ticker === null) {
    timeline = <p className="mt-4 text-[14px] font-semibold text-muted">{t("behind.tlNoTickers", { id: run.id })}</p>;
  } else if (own.length === 0) {
    timeline = <p className="mt-4 text-[14px] font-semibold text-muted">{t("behind.tlNoStages", { id: run.id })}</p>;
  } else {
    timeline = <AgentTimeline ticker={ticker} stages={own} />;
  }

  return (
    <div className={`flex flex-col gap-3.5 ${lang === "hi" ? "deva" : ""}`}>
      {/* header (52) */}
      <div className="flex-none h-[52px] flex items-end justify-between gap-4">
        <div className="min-w-0">
          {run?.status === "partial" ? (
            <p className="eyebrow truncate" role="status">
              {t("behind.partial", { id: run.id, done: run.stocks_done, total: run.stocks_total })}
            </p>
          ) : (
            <p className={`eyebrow truncate ${lang === "hi" ? "!tracking-normal !text-[13px]" : ""}`}>
              {t("behind.eyebrow")}
              {old ? <span className="ml-2 cs cs-op normal-case tracking-normal">{t("behind.old")}</span> : null}
            </p>
          )}
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight truncate">
            {run ? t("behind.title", { id: run.id }) : t("behind.titleNone")}
          </h1>
        </div>
        <div className="flex items-center gap-3 flex-none">
          {run ? (
            <p className="text-[13px] font-semibold text-muted text-right leading-snug num" data-testid="header-note">
              {t("behind.headerTook", { id: run.id, time: fmtDuration(run.cost.seconds, lang) })}
              <br />
              {t("behind.headerCost", { inr: fmtInr(run.cost.inr) })}
            </p>
          ) : null}
          <button
            type="button"
            className="btn-go h-12 px-5 text-[15px] flex items-center gap-2"
            disabled={apiDown || busy}
            onClick={again.ask}
          >
            <Icon id="i-refresh" className={`w-[18px] h-[18px] ${busy ? "motion-safe:animate-spin" : ""}`} />
            {buttonLabel}
          </button>
        </div>
      </div>

      {/* stat tiles (94) */}
      <div className="flex-none h-[94px] grid grid-cols-6 gap-3">
        <StatTile
          label={t("behind.tileCalls")}
          testId="tile-calls"
          value={show((c) => nfIN.format(c.llm_calls))}
          sub={cost && stocks > 0 ? t("behind.tileCallsSub", { n: Math.round(cost.llm_calls / stocks) }) : undefined}
        />
        <StatTile
          label={t("behind.tileTokens")}
          testId="tile-tokens"
          value={show((c) => (
            <>
              {fmtTokens(c.input_tokens)}{" "}
              <span className="text-[14px] font-bold text-muted">{t("behind.tileTokensIn")}</span>
            </>
          ))}
          sub={cost ? t("behind.tileTokensSub", { out: fmtTokens(cost.output_tokens) }) : undefined}
        />
        <StatTile
          tone="accent"
          label={runId === null ? t("behind.tileCostNone") : t("behind.tileCost", { id: runId })}
          testId="tile-cost"
          value={show((c) => fmtInr(c.inr))}
          sub={cost ? t("behind.tileCostSub", { usd: fmtUsd(cost.usd) }) : undefined}
        />
        <StatTile
          label={t("behind.tileTime")}
          testId="tile-time"
          value={show((c) => fmtDuration(c.seconds, lang))}
          sub={cost ? t("behind.tileTimeSub") : undefined}
        />
        <StatTile
          label={t("behind.tileCache")}
          testId="tile-cache"
          value={show((c) => `${String(Math.round(c.cache_hit_pct))}%`)}
          sub={cost ? t("behind.tileCacheSub") : undefined}
        />
        <StatTile
          label={t("behind.tilePer")}
          testId="tile-per"
          value={show(() => (per === null ? t("behind.na") : `₹${per.toFixed(2)}`))}
          sub={cost && stocks > 0 ? t("behind.tilePerSub", { inr: fmtInr(cost.inr), n: stocks }) : undefined}
        />
      </div>

      {/* timeline + last runs (308) */}
      {runFailed ? (
        <div className="flex-none h-[308px]">
          <StateCard
            kind="error"
            title={t("behind.errorTitle")}
            body={t("behind.errorBody")}
            code={latest.error?.code}
            action={{ label: t("behind.retry"), onClick: refetchAll, icon: "refresh" }}
            focusOnMount={false}
          />
        </div>
      ) : (
        <div className="flex-none h-[308px] grid grid-cols-[628px_minmax(0,1fr)] gap-3.5">
          <section className="card p-4 overflow-hidden" aria-labelledby="behind-tl">
            <div className="flex items-baseline justify-between gap-3">
              <h2 id="behind-tl" className="text-[17px] font-extrabold truncate">
                {t("behind.tlTitle")}
              </h2>
              {ticker !== null && tickers.length > 0 ? (
                <p className="text-[13px] font-bold num flex items-center gap-1.5 flex-none">
                  <label className="sr-only" htmlFor="behind-ticker">
                    {t("behind.tlPick")}
                  </label>
                  <select
                    id="behind-ticker"
                    className="text-dost-deep font-bold bg-transparent rounded-md min-h-8 px-1 border border-line"
                    value={ticker}
                    onChange={(e) => {
                      setPicked(e.target.value);
                    }}
                  >
                    {tickers.map((tk) => (
                      <option key={tk} value={tk}>
                        {tk}
                      </option>
                    ))}
                  </select>
                  <span className="text-muted font-semibold" data-testid="tl-meta">
                    · {t("behind.tlMeta", { time: fmtDuration(ownMs / 1000, lang), calls: ownCalls })}
                  </span>
                </p>
              ) : null}
            </div>
            {timeline}
          </section>

          <section className="card p-4 overflow-hidden" aria-labelledby="behind-runs">
            <div className="flex items-baseline justify-between">
              <h2 id="behind-runs" className="text-[17px] font-extrabold">
                {t("behind.runsTitle")}
              </h2>
              <p className="text-[13px] font-semibold text-muted">{t("behind.runsSub")}</p>
            </div>
            <RunsTable runs={list.data?.runs ?? (list.status === "error" ? [] : null)} />
          </section>
        </div>
      )}

      {/* model + data, run log (272) */}
      <div className="flex-none h-[272px] grid grid-cols-[548px_minmax(0,1fr)] gap-3.5">
        <section className="card p-4 overflow-hidden" aria-label={t("behind.stackTitle")}>
          <DeclaredStack health={health.data} api={reach} />
        </section>
        <section className="card p-4 overflow-hidden flex flex-col" aria-labelledby="behind-log">
          <div className="flex items-baseline justify-between">
            <h2 id="behind-log" className="text-[17px] font-extrabold">
              {t("behind.logTitle")}
            </h2>
            {run ? (
              <p className="text-[13px] font-semibold text-muted num">
                {t("behind.logSub", { id: run.id, n: LOG_LINES })}
              </p>
            ) : null}
          </div>
          <div className="flex-1 min-h-0">
            {loadingRun || (run !== null && detail.data === null && detail.status !== "error") ? (
              <Skeleton h={160} w="100%" className="mt-2" />
            ) : (
              <RunLog lines={detail.data?.log ?? []} />
            )}
          </div>
          <GuardrailLine className="mt-2 flex-none" />
        </section>
      </div>

      <Modal open={again.confirming} onClose={again.cancel} title={t("behind.confirmTitle", { total })}>
        <p className="text-[15px] font-medium">
          {run
            ? t("behind.confirmBody", { time: fmtDuration(run.cost.seconds, lang), inr: fmtInr(run.cost.inr) })
            : t("behind.confirmBodyNone")}
        </p>
        <GuardrailLine className="mt-3" />
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" className="btn-sec h-11 px-4" onClick={again.cancel}>
            {t("behind.confirmNo")}
          </button>
          <button type="button" className="btn-go h-11 px-5" onClick={again.confirm}>
            {t("behind.confirmYes")}
          </button>
        </div>
      </Modal>
      {again.toast ? (
        <Toast message={again.toast.message} tone={again.toast.tone} onDismiss={again.dismissToast} />
      ) : null}
    </div>
  );
}
