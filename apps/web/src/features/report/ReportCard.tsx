import { useCallback, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import StateCard from "@/components/ui/StateCard";
import Toast from "@/components/ui/Toast";
import { useApi } from "@/hooks/useApi";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Calibration, LedgerRow, LedgerSummary as Summary, Run } from "@/types";
import AppendOnlyBanner from "./components/AppendOnlyBanner";
import CalibrationCard, { type CalibrationStatus } from "./components/CalibrationCard";
import ExportButtons from "./components/ExportButtons";
import LedgerSummary from "./components/LedgerSummary";
import LedgerTable, { PAGE_SIZE } from "./components/LedgerTable";
import ReadmePreview from "./components/ReadmePreview";
import { copyText, selectContents, useReadme } from "./components/readme";
import { istClock, parsePage, type RowView } from "./components/rowModel";

/** The API's 404 codes for "nothing to show yet" (not failures): no run before the first one, no backtest file. */
const NO_RUN = "no_run_yet";
const NO_BACKTEST = "no_backtest";

interface LedgerPage {
  rows: LedgerRow[];
  total: number;
}

interface ToastState {
  message: string;
  tone: "info" | "error";
}

/**
 * Report card (spec 07): the append-only forecast ledger with struck old versions, the BACKTEST calibration card
 * with its caveat, and the CSV / README exports. Every number is read from the API; none is computed or invented
 * here, and no live accuracy figure is shown before forecasts resolve.
 */
export default function ReportCard() {
  const { t, lang } = useLang();
  const [search, setSearch] = useSearchParams();
  const page = parsePage(search.get("page"));
  const offset = (page - 1) * PAGE_SIZE;

  const summary = useApi<Summary>("/api/ledger/summary");
  const ledger = useApi<LedgerPage>(`/api/ledger?run=latest&limit=${String(PAGE_SIZE)}&offset=${String(offset)}`);
  const calibration = useApi<Calibration>("/api/calibration/backtest");
  const run = useApi<Run>("/api/runs/latest");
  const readme = useReadme();
  const previewRef = useRef<HTMLDivElement>(null);

  const [selected, setSelected] = useState<{ page: number; chance: number } | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);
  const dismiss = useCallback(() => {
    setToast(null);
  }, []);

  const onPage = (next: number) => {
    const params = new URLSearchParams(search);
    if (next <= 1) params.delete("page");
    else params.set("page", String(next));
    setSearch(params);
  };
  const onSelect = useCallback(
    (row: RowView) => {
      setSelected({ page, chance: row.firstChance });
    },
    [page],
  );

  const copy = async () => {
    if (readme.text === null) return;
    if (await copyText(readme.text)) {
      setToast({ message: t("report.copied"), tone: "info" });
    } else {
      selectContents(previewRef.current);
      setToast({ message: t("report.copyBlocked"), tone: "error" });
    }
  };
  const onCopy = () => {
    void copy();
  };

  const noRun = summary.error?.code === NO_RUN;
  const summaryData = noRun ? null : summary.data;
  const rows = ledger.data?.rows ?? [];
  const total = ledger.data?.total ?? 0;
  const firstChance = rows[0]?.versions[0]?.p_yes ?? null;
  const selectedChance = selected?.page === page ? selected.chance : firstChance;

  let calStatus: CalibrationStatus = "loading";
  if (calibration.data) calStatus = "ready";
  else if (calibration.error?.code === NO_BACKTEST) calStatus = "missing";
  else if (calibration.status === "error") calStatus = "error";
  const liveFrom = calibration.data?.live_resolves_from ?? summaryData?.next_resolution ?? null;

  let replace = null;
  if (ledger.status === "error" && !ledger.data) {
    replace = (
      <StateCard
        kind="error"
        title={t("report.ledgerError")}
        body={t("report.ledgerErrorBody")}
        code={ledger.error?.code}
        action={{ label: t("report.tryAgain"), onClick: ledger.refetch, icon: "refresh" }}
        focusOnMount={false}
      />
    );
  } else if (ledger.status === "ready" && total === 0) {
    replace = <StateCard kind="empty" title={t("report.emptyTitle")} body={t("report.emptyBody")} />;
  }

  const r = run.data;
  const savedAt = r ? (r.committed_at ?? r.started_at) : null;
  const eyebrow =
    r && savedAt
      ? t("report.eyebrowRun", {
          run: summaryData?.run_id ?? r.id,
          saved: `${dateLong(savedAt, lang)}, ${istClock(savedAt)} IST`,
          weeks: r.horizon_weeks,
        })
      : t("report.eyebrow");

  return (
    <div className={`flex flex-col h-full ${lang === "hi" ? "deva" : ""}`}>
      <div className="flex items-end justify-between gap-4 h-[50px] flex-none">
        <div className="min-w-0">
          <p className={`eyebrow truncate ${lang === "hi" ? "!tracking-normal !text-[13px]" : ""}`}>{eyebrow}</p>
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight truncate">{t("report.title")}</h1>
        </div>
        <ExportButtons onCopy={onCopy} canCopy={readme.status === "ready"} />
      </div>

      <div className="mt-3 grid grid-cols-[minmax(0,1fr)_332px] gap-4 items-start min-h-0">
        <div className="min-w-0">
          <LedgerSummary summary={summaryData} loading={summary.status === "loading" || summary.status === "idle"} />
          <AppendOnlyBanner />
          <LedgerTable
            rows={rows}
            total={total}
            page={page}
            loading={ledger.status === "loading" || ledger.status === "idle"}
            onPage={onPage}
            onSelect={onSelect}
            notScored={liveFrom ? t("report.notScored", { date: dateLong(liveFrom, lang) }) : null}
            replace={replace}
          />
        </div>
        <div className="space-y-3 min-w-0">
          <CalibrationCard
            status={calStatus}
            calibration={calibration.data}
            selected={selectedChance}
            liveFrom={liveFrom}
            onRetry={calibration.refetch}
          />
          <ReadmePreview ref={previewRef} readme={readme} onCopy={onCopy} onRetry={readme.retry} />
        </div>
      </div>
      {toast ? <Toast message={toast.message} tone={toast.tone} onDismiss={dismiss} /> : null}
    </div>
  );
}
