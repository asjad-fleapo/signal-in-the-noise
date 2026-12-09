import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useShellData } from "@/components/shell/ShellData";
import StateCard from "@/components/ui/StateCard";
import Toast, { type ToastAction } from "@/components/ui/Toast";
import { useApi } from "@/hooks/useApi";
import { useLang } from "@/i18n";
import { readCache } from "@/lib/api";
import type { Calibration, ForecastsResponse, Research as ResearchDoc } from "@/types";
import FindingsCard from "./components/FindingsCard";
import ReceiptDrawer from "./components/ReceiptDrawer";
import ResearchTabs from "./components/ResearchTabs";
import RunStatusChip from "./components/RunStatusChip";
import LoadProblem from "./components/LoadProblem";
import StockHeader, { PageTitle } from "./components/StockHeader";
import TeamChat from "./components/TeamChat";
import { useResearchUrl } from "./components/useResearchUrl";
import VerdictPanel from "./components/VerdictPanel";
import { panelId, tabId, weight } from "./components/logic";

/** Poll the research doc this often while a run is writing it (spec 03 shortcut instead of SSE). */
export const POLL_MS = 3_000;
/** NSE symbols in the 40-stock universe: upper-case letters, digits, "&" and "-". */
const TICKER_RE = /^[A-Z0-9&-]{1,20}$/;
const FORECAST_KEYS = ["/api/forecasts?run=latest&sort=p_desc", "/api/forecasts"];

/** "#1 of 40 today" from a forecasts list another screen already cached; null when there is none. */
function cachedRank(ticker: string): number | null {
  for (const key of FORECAST_KEYS) {
    const list = readCache<ForecastsResponse>(key)?.data.forecasts;
    if (!list) continue;
    const i = [...list].sort((a, b) => b.p_yes - a.p_yes).findIndex((f) => f.ticker === ticker);
    if (i >= 0) return i + 1;
  }
  return null;
}

interface ToastState {
  message: string;
  tone?: "info" | "error";
  action?: ToastAction;
}

/** Research: findings, the team's chat, the Judge's verdict and the receipt drawer (specs 03-05). */
export default function Research() {
  const { t } = useLang();
  const navigate = useNavigate();
  const { portfolio, refreshShell } = useShellData();
  const ticker = (useParams().ticker ?? "").toUpperCase();
  const valid = TICKER_RE.test(ticker);
  const url = useResearchUrl();
  const [poll, setPoll] = useState(false);
  const api = useApi<ResearchDoc>(valid ? `/api/research/${encodeURIComponent(ticker)}` : null, {
    pollMs: poll ? POLL_MS : undefined,
  });
  const calibration = useApi<Calibration>("/api/calibration/backtest").data;
  const rank = useMemo(() => cachedRank(ticker), [ticker]);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [badLabel, setBadLabel] = useState<string | null>(null);
  const doc = api.data;

  const running = doc?.status === "running";
  if (running !== poll) setPoll(running);
  // A receipt label that is not in this doc: drop it and say so, never an empty drawer (spec 05 Logic 2).
  const bad = doc !== null && url.receipt !== null && !doc.receipts.some((r) => r.label === url.receipt);
  if (bad && badLabel !== url.receipt) {
    setBadLabel(url.receipt);
    setToast({ message: t("research.unknownReceipt"), tone: "error" });
  }
  const { setReceipt } = url;
  useEffect(() => {
    if (bad) setReceipt(null);
  }, [bad, setReceipt]);

  const unknown = !valid || api.error?.code === "unknown_ticker";
  const problem = unknown || (doc === null && api.error !== null);

  const onAdded = (w: number) => {
    refreshShell();
    api.refetch();
    const action = { label: t("research.viewPortfolio"), onClick: () => void navigate("/portfolio") };
    setToast({ message: t("research.added", { name: doc?.name ?? ticker, w: weight(w) }), action });
  };

  return (
    <div className="h-full flex flex-col gap-4">
      <div className="flex items-center gap-4 min-h-[60px]">
        {doc ? <StockHeader research={doc} rank={rank} /> : <PageTitle ticker={ticker} />}
        <div className={`ml-auto flex items-center gap-3 ${problem ? "hidden" : ""}`}>
          <ResearchTabs tab={url.tab} onChange={url.setTab} />
          {doc && (
            <RunStatusChip
              status={doc.status}
              runId={doc.run_id}
              generatedAt={doc.generated_at}
              onRefresh={api.refetch}
            />
          )}
        </div>
      </div>
      {problem && <LoadProblem unknown={unknown} error={api.error} onRetry={api.refetch} />}
      {doc?.status === "failed" && (
        <StateCard
          kind="error"
          size="banner"
          title={t("research.failedTitle", { name: doc.name })}
          action={{ label: t("research.tryAgain"), onClick: api.refetch }}
        />
      )}
      <div
        role="tabpanel"
        id={panelId(url.tab)}
        aria-labelledby={tabId(url.tab)}
        className={`flex-1 min-h-0 ${problem ? "hidden" : ""}`}
      >
        {!doc ? null : url.tab === "team" ? (
          <div className="h-full grid grid-cols-[506px_1fr] gap-5">
            <FindingsCard research={doc} activeReceipt={url.receipt} onReceipt={url.setReceipt} />
            <TeamChat
              research={doc}
              activeReceipt={url.receipt}
              onReceipt={url.setReceipt}
              onSeeVerdict={() => url.setTab("verdict")}
            />
          </div>
        ) : (
          <VerdictPanel
            research={doc}
            calibration={calibration}
            portfolio={portfolio}
            activeReceipt={url.receipt}
            onReceipt={url.setReceipt}
            onSeeChat={() => url.setTab("team")}
            onAdded={onAdded}
            onAddFailed={() => setToast({ message: t("research.addFailed"), tone: "error" })}
          />
        )}
      </div>
      {url.receipt !== null && !bad && (
        <ReceiptDrawer label={url.receipt} research={doc} onClose={() => url.setReceipt(null)} onGo={url.setReceipt} />
      )}
      {toast && <Toast {...toast} onDismiss={() => setToast(null)} />}
    </div>
  );
}
