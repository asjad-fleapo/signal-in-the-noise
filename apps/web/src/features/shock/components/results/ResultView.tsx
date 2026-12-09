import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { useApi } from "@/hooks/useApi";
import { type StringKey, useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { ForecastsResponse, Receipt, ShockResult } from "@/types";
import { FORECASTS_PATH, SHOCK_STEPS } from "../constants";
import ReceiptSheet from "../ReceiptSheet";
import StepList from "../StepList";
import CostCard from "./CostCard";
import ResultActions from "./ResultActions";
import ResultFake from "./ResultFake";
import ResultInjection from "./ResultInjection";
import ResultReal from "./ResultReal";
import ShockItemCard from "./ShockItemCard";
import { useFillHeight, useResultKeys } from "./hooks";
import {
  type ResultLabels,
  type Translate,
  announcement,
  heldTickers,
  justArrived,
  nameOf,
  prefersReducedMotion,
  rankDiffs,
  resultSteps,
  runTime,
  stoppedStep,
} from "./resultModel";

const STEP_TITLE: Record<(typeof SHOCK_STEPS)[number], StringKey> = {
  received: "shock.stepReceived",
  scan: "shock.stepScan",
  verify: "shock.stepVerify",
  research: "shock.stepResearch",
  debate: "shock.stepDebate",
  judge: "shock.stepJudge",
  risk: "shock.stepRisk",
};

const colLabel = "text-[13px] font-extrabold text-coral-deep tracking-wider uppercase flex-none";
/** The result frames show the finished list a little tighter than the live frame, so all 7 rows fit (spec 12 §9: step titles 16 px). */
const compactSteps =
  "[&_.steps]:!gap-0.5 [&_.step]:!py-[5px] [&_.step]:!gap-2.5 [&_.bx]:!size-7 [&_.st]:!text-[16px] [&_.sd]:!mt-0 [&_.rc.lg]:!h-7 [&_.step.skip]:!py-[2px] [&_.step.skip_.bx]:!size-6";
const pill = "rounded-full bg-mist px-2.5 py-0.5 text-[12px] font-bold text-wait-deep num whitespace-nowrap";

/** The one-line verdict ("Real news. We re-thought 4 stocks.", "Fake. We stopped it at step 3."). */
function verdict(result: ShockResult, t: Translate): string {
  if (result.status === "failed") return t("shockResult.verdictFailed");
  const n = stoppedStep(result) ?? SHOCK_STEPS.length;
  switch (result.outcome) {
    case "changed": {
      const moved = rankDiffs(result.diffs, []).length;
      if (moved === 0) return t("shockResult.verdictChangedNone");
      return moved === 1 ? t("shockResult.verdictChangedOne") : t("shockResult.verdictChanged", { n: moved });
    }
    case "rejected":
      return t("shockResult.verdictRejected", { n });
    case "quarantined":
      return t("shockResult.verdictQuarantined", { n });
    default:
      return t("shockResult.verdictHeld", { n });
  }
}

/**
 * Frames 12–14: the finished check in three columns (what was added · what we did · what it means for you).
 * The layout of column 3 is picked by `outcome`. Built from the `ShockResult` alone, so a reload shows the
 * same screen as the live stream did, with no animation. On arrival focus moves to the hero heading and a
 * polite live region reads the outcome. The page never writes anything.
 */
export default function ResultView({ result }: { result: ShockResult }) {
  const { t, lang } = useLang();
  const navigate = useNavigate();
  const location = useLocation();
  const forecasts = useApi<ForecastsResponse>(FORECASTS_PATH);
  const [animate] = useState(() => justArrived(location.state, result, Date.now()) && !prefersReducedMotion());
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [mounted, setMounted] = useState(false);
  const heroRef = useRef<HTMLHeadingElement>(null);
  const reportRef = useRef<HTMLAnchorElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const height = useFillHeight(rootRef);

  const names = useMemo(
    () => new Map((forecasts.data?.forecasts ?? []).map((f) => [f.ticker, f.name])),
    [forecasts.data],
  );
  const name = useCallback((ticker: string) => nameOf(ticker, result, names), [result, names]);
  const steps = useMemo(() => resultSteps(result, t, lang), [result, t, lang]);
  const run = forecasts.data?.run ?? null;
  const stopped = stoppedStep(result);
  const labels = result as ShockResult & ResultLabels;
  const hero = rankDiffs(result.diffs, heldTickers(result)).at(0);

  // Focus the hero heading, then fill the live region a beat later so screen readers announce it.
  useEffect(() => {
    heroRef.current?.focus();
    const id = setTimeout(() => {
      setMounted(true);
    }, 0);
    return () => {
      clearTimeout(id);
    };
  }, []);

  useResultKeys({
    r: () => reportRef.current?.focus(),
    n: () => void navigate("/shock"),
  });

  const openReceipt = (label: string, ticker?: string) => {
    const fresh = result.new_receipts.find((r) => r.label === label);
    if (fresh) setReceipt(fresh);
    else if (ticker)
      void navigate(`/research/${encodeURIComponent(ticker)}?tab=verdict&receipt=${encodeURIComponent(label)}`);
  };

  const hero3 =
    result.status !== "failed" && result.outcome === "changed" ? (
      <ResultReal
        result={result}
        headingRef={heroRef}
        nameOf={name}
        resolvesOn={run?.resolves_on ?? null}
        animate={animate}
        onReceipt={openReceipt}
      />
    ) : result.status !== "failed" && result.outcome === "quarantined" ? (
      <ResultInjection result={result} headingRef={heroRef} nameOf={name} />
    ) : (
      <ResultFake result={result} headingRef={heroRef} nameOf={name} />
    );

  return (
    <div
      ref={rootRef}
      className="grid grid-cols-[280px_324px_1fr] gap-4"
      style={height === null ? undefined : { height }}
      data-outcome={result.outcome}
    >
      <section className="flex flex-col gap-2.5 min-h-0" aria-labelledby="shock-res-col1">
        <h2 id="shock-res-col1" className={colLabel}>
          {t("shockResult.col1")}
        </h2>
        <p className="text-[17px] font-extrabold leading-snug flex-none">{verdict(result, t)}</p>
        <ul className="flex flex-wrap gap-1.5 flex-none">
          <li className={pill}>{result.id}</li>
          <li className={pill}>{istShort(result.item.received_at, lang)}</li>
          <li className={pill}>
            {hero && result.ledger_rows_written > 0
              ? t("shockResult.versionPill", { v: hero.version })
              : t("shockResult.noVersionPill")}
          </li>
          {labels.sample_note && (
            <li className="rounded-full bg-skep-soft text-skep-deep px-2.5 py-0.5 text-[12px] font-bold">
              {t("shockResult.sampleTag")}
            </li>
          )}
          {labels.replay_note && (
            <li className="rounded-full bg-skep-soft text-skep-deep px-2.5 py-0.5 text-[12px] font-bold">
              {t("shockResult.replayTag")}
            </li>
          )}
        </ul>
        <div className="min-h-0 overflow-hidden">
          <ShockItemCard result={result} />
        </div>
        <ResultActions reportRef={reportRef} />
      </section>

      <section className="flex flex-col gap-2.5 min-h-0" aria-labelledby="shock-res-col2">
        <h2 id="shock-res-col2" className={colLabel}>
          {t("shockResult.col2")}
        </h2>
        <p className="text-[15px] font-bold flex-none num">
          {stopped !== null && result.status !== "failed"
            ? t("shockResult.stoppedSummary", { n: stopped, time: runTime(result.cost.seconds, t) })
            : t("shockResult.allDone", { time: runTime(result.cost.seconds, t) })}
        </p>
        <div className={`card !rounded-[22px] p-1.5 min-h-0 overflow-hidden flex-1 ${compactSteps}`}>
          <StepList
            steps={steps}
            activeReceipt={receipt?.label ?? null}
            onReceipt={(label) => {
              openReceipt(label);
            }}
          />
        </div>
        <CostCard
          result={result}
          fullRun={run?.kind === "full" ? run.cost : null}
          stepName={result.stopped_at ? t(STEP_TITLE[result.stopped_at]) : null}
        />
      </section>

      <section className="flex flex-col min-h-0" aria-labelledby="shock-hero">
        {hero3}
      </section>

      <p className="sr-only" role="status" aria-live="polite">
        {mounted ? announcement(result, t, names) : ""}
      </p>
      <ReceiptSheet
        receipt={receipt}
        onClose={() => {
          setReceipt(null);
        }}
      />
    </div>
  );
}
