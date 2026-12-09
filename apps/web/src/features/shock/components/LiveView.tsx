import { useEffect, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import { useApi } from "@/hooks/useApi";
import { type StringKey, useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { Forecast, ForecastsResponse, ShockResult } from "@/types";
import { elapsedSeconds, useClock, useShockStream } from "../useShockStream";
import { FORECASTS_PATH, FRESH_MS, SHOCK_WATCH } from "./constants";
import { type RunStory, currentTicker, deriveSteps, runStory, stepCounts, stoppedEarly } from "./deriveSteps";
import type { ShockIdleState, ShockLiveRouteState } from "./IdleView";
import LiveDebate from "./LiveDebate";
import MissingCheck from "./MissingCheck";
import ReceiptSheet from "./ReceiptSheet";
import ResultView from "./results/ResultView";
import RunMeter from "./RunMeter";
import ShockHeader, { type PillTone } from "./ShockHeader";
import StepList from "./StepList";
import StepProgress from "./StepProgress";
import SubmittedItem from "./SubmittedItem";
import WatchGrid from "./WatchGrid";

const STORY_WORDS: Record<RunStory["kind"], StringKey> = {
  checking: "shock.storyChecking",
  real: "shock.storyReal",
  stopped: "shock.storyStopped",
  held: "shock.storyHeld",
  broken: "shock.storyBroken",
};

function routeStart(state: unknown): number | null {
  const at = (state as Partial<ShockLiveRouteState> | null)?.startedAt;
  return typeof at === "number" ? at : null;
}

function stockName(ticker: string, forecasts: Forecast[], result: ShockResult | null): string {
  return (
    forecasts.find((f) => f.ticker === ticker)?.name ?? result?.diffs.find((d) => d.ticker === ticker)?.name ?? ticker
  );
}

const colLabel = "text-[13px] font-extrabold text-coral-deep tracking-wider uppercase";

/** Frame 11: the check running live, then (after an 800 ms hold) the result for its outcome. */
export default function LiveView({ shockId }: { shockId: string }) {
  const { t, lang } = useLang();
  const navigate = useNavigate();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const startedByUs = routeStart(location.state);
  const [fresh] = useState(() => startedByUs !== null && Date.now() - startedByUs < FRESH_MS);

  const head = useApi<ShockResult>(`/api/shock/${shockId}`);
  const forecasts = useApi<ForecastsResponse>(FORECASTS_PATH);
  const item = head.data?.item ?? null;
  const serverDone = head.data?.status === "done";
  const streamOn = fresh || head.data?.status === "running";
  const receivedAt = item ? Date.parse(item.received_at) : Number.NaN;

  const live = useShockStream(streamOn ? shockId : null, {
    startedAt: startedByUs ?? (Number.isNaN(receivedAt) ? null : receivedAt),
    fresh,
  });
  const failed = live.error !== null || head.data?.status === "failed";
  const running = streamOn && live.result === null && !failed;
  const now = useClock(running);
  const seconds = elapsedSeconds(now, live.startedAt, live.result?.cost.seconds ?? null);
  const steps = deriveSteps(live, failed);
  const story = runStory(steps);
  const counts = stepCounts(steps);

  // On a break, read the shock once more to learn how many ledger rows were written before it.
  const { refetch } = head;
  const hasError = live.error !== null;
  useEffect(() => {
    if (hasError) refetch();
  }, [hasError, refetch]);

  const openReceipt = params.get("receipt");
  const receipt = live.receipts.find((r) => r.label === openReceipt) ?? null;
  const showReceipt = (label: string) => {
    setParams((p) => {
      p.set("receipt", label);
      return p;
    });
  };
  const closeReceipt = () => {
    setParams((p) => {
      p.delete("receipt");
      return p;
    });
  };

  const header = (pill: { tone: PillTone; text: string }) => (
    <ShockHeader
      eyebrow={t("shock.eyebrowLive", { id: shockId })}
      lead={t("shock.titleLiveLead")}
      tail={t("shock.titleLiveTail")}
      pill={pill}
    />
  );

  if (head.error?.status === 404) return <MissingCheck eyebrow={t("shock.eyebrowLive", { id: shockId })} />;

  const result = live.resultReady ? live.result : serverDone && !streamOn ? head.data : null;
  if (result) {
    return (
      <div className="h-full flex flex-col">
        {header({ tone: "done", text: t("shock.pillDone") })}
        <div className="mt-4">
          <ResultView result={result} />
        </div>
      </div>
    );
  }

  const fc = forecasts.data?.forecasts ?? [];
  const tickers = live.tickers.length > 0 ? live.tickers : item && item.tickers.length > 0 ? item.tickers : SHOCK_WATCH;
  const chatTicker = currentTicker(live);
  const early = stoppedEarly(story);

  const pill: { tone: PillTone; text: string } = failed
    ? { tone: "warn", text: t("shock.pillBroken") }
    : story.kind === "stopped" || story.kind === "held"
      ? { tone: "stopped", text: t("shock.pillStopped", { n: story.n }) }
      : live.conn === "polling"
        ? { tone: "warn", text: t("shock.pillPaused") }
        : live.conn === "retrying"
          ? { tone: "warn", text: t("shock.pillRetry") }
          : live.result
            ? { tone: "done", text: t("shock.pillDone") }
            : counts.done === 0 && counts.running === 0
              ? { tone: "running", text: t("shock.pillConnecting") }
              : { tone: "running", text: t("shock.pillRunning", { n: counts.current }) };

  const rows = head.data?.ledger_rows_written ?? 0;
  const retry = () => {
    const state: ShockIdleState = { refill: item?.title };
    void navigate("/shock", { state });
  };

  return (
    <div className="h-full flex flex-col">
      {header(pill)}
      <div className="mt-4 flex-1 min-h-0 grid grid-cols-[360px_380px_1fr] gap-5">
        <section className="flex flex-col min-h-0" aria-labelledby="shock-live-col1">
          <h2 id="shock-live-col1" className={colLabel}>
            {t("shock.col1LiveLabel")}
          </h2>
          <p className="mt-0.5 text-[15px] font-bold">
            {item ? t("shock.savedAt", { time: istShort(item.received_at, lang) }) : t("shock.loadingCheck")}
          </p>
          <div className="mt-2.5">
            {item ? <SubmittedItem item={item} locked={!failed} /> : <Skeleton h={180} className="rounded-[22px]" />}
          </div>
          <div className="mt-3">
            <RunMeter seconds={seconds} cost={live.cost} running={running} />
          </div>
          <div className="mt-3">
            <StepProgress steps={steps} />
          </div>
          <button
            type="button"
            disabled
            className="btn-go mt-auto h-16 w-full text-[21px] flex items-center justify-center gap-3 flex-none"
          >
            {running && (
              <span
                className="w-5 h-5 rounded-full border-[3px] border-white/40 border-t-white animate-spin motion-reduce:hidden"
                aria-hidden="true"
              />
            )}
            {t("shock.checking")}
          </button>
          <p className="mt-2.5 text-[13.5px] font-semibold text-muted text-center flex-none">{t("shock.oneAtATime")}</p>
        </section>

        <section className="flex flex-col min-h-0" aria-labelledby="shock-live-col2">
          <h2 id="shock-live-col2" className={colLabel}>
            {t("shock.col2Label")}
          </h2>
          <p className="mt-0.5 text-[15px] font-bold">
            {t(STORY_WORDS[story.kind], { n: "n" in story ? story.n : 0 })}
          </p>
          <div className="mt-2.5 card !rounded-[22px] p-2 min-h-0 overflow-hidden">
            <StepList steps={steps} now={now} activeReceipt={openReceipt} onReceipt={showReceipt} />
          </div>
          {live.conn === "polling" && !failed && (
            <p className="mt-3 text-[14px] font-bold text-skep-deep flex items-center gap-2" role="status">
              <Icon id="i-wifi-off" className="w-4 h-4" />
              {t("shock.paused")}
            </p>
          )}
        </section>

        <section className="flex flex-col min-h-0" aria-labelledby="shock-live-col3">
          <h2 id="shock-live-col3" className={colLabel}>
            {t("shock.col3LiveLabel")}
          </h2>
          {chatTicker && (
            <p className="mt-0.5 text-[15px] font-bold">
              {stockName(chatTicker, fc, live.result)}{" "}
              <span className="text-muted font-semibold">
                · {t("shock.stockOf", { i: live.tickers.indexOf(chatTicker) + 1, n: live.tickers.length })}
              </span>
            </p>
          )}
          <div className="mt-2.5 flex-1 min-h-0 flex flex-col">
            {failed ? (
              <StateCard
                kind="error"
                title={rows > 0 ? t("shock.errorPartial", { n: rows }) : t("shock.errorNone")}
                code={live.error?.code}
                action={{ label: t("shock.tryAgain"), onClick: retry, icon: "refresh" }}
                secondary={{ label: t("shock.seeReport"), onClick: () => void navigate("/report-card") }}
              />
            ) : chatTicker ? (
              <LiveDebate
                ticker={chatTicker}
                turns={live.turns[chatTicker]}
                receipts={live.receipts}
                earlier={live.tickers
                  .slice(0, live.tickers.indexOf(chatTicker))
                  .filter((x) => x in live.turns)
                  .map((x) => ({ name: stockName(x, fc, live.result), n: live.turns[x].length }))}
                activeReceipt={openReceipt}
                onReceipt={showReceipt}
              />
            ) : (
              <p className="rounded-[20px] border-2 border-dashed border-[#DAD6F6] px-4 py-3 text-[14px] font-semibold">
                {early ? t("shock.teamSkipped") : t("shock.teamWaits")}
              </p>
            )}
          </div>
          <div className="mt-3">
            <WatchGrid
              tickers={tickers}
              forecasts={fc}
              mode="updating"
              diffs={live.diffs}
              unchanged={early || failed}
            />
          </div>
          <p className="mt-3 gr">
            <Icon id="i-cap" />
            <span>
              <b>{t("shock.grLiveLead")}</b> {t("shock.grLiveBody")}
            </span>
          </p>
        </section>
      </div>
      <ReceiptSheet receipt={receipt} onClose={closeReceipt} />
    </div>
  );
}
