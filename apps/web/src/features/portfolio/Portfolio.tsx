import { useMemo } from "react";
import { useShellData } from "@/components/shell/ShellData";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import { useApi } from "@/hooks/useApi";
import { useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import type { Backtest, ForecastsResponse, Portfolio as Book } from "@/types";
import BacktestCard, { type BacktestStatus } from "./components/BacktestCard";
import { stopActive, stopPct } from "./components/bookModel";
import DrawdownChart from "./components/DrawdownChart";
import HoldingsTable from "./components/HoldingsTable";
import LimitMeters from "./components/LimitMeters";
import LiveBookCard from "./components/LiveBookCard";
import { BACKTEST_PATH, FORECASTS_PATH, PORTFOLIO_PATH } from "./components/paths";
import PortfolioHeader from "./components/PortfolioHeader";

/** The API's 404 code when `backtest.json` has not been written yet. */
const NO_BACKTEST = "no_backtest";
const POLL_OPEN_MS = 60_000;

/**
 * Practice portfolio (spec 15): the LIVE paper book and the BACKTEST of the same rules in two visibly different
 * panels, the three safety limits, the holdings and the backtest dips against the −8% stop. The page formats what
 * the API computed; it never estimates a risk number, and the two modes are never mixed in one panel.
 */
export default function Portfolio() {
  const { t, lang } = useLang();
  const app = useAppStateContext();
  const { market } = useShellData();
  const book = useApi<Book>(PORTFOLIO_PATH, { pollMs: market.data?.market_open ? POLL_OPEN_MS : undefined });
  const backtest = useApi<Backtest>(BACKTEST_PATH);
  const forecasts = useApi<ForecastsResponse>(FORECASTS_PATH);

  const dayChange = useMemo(
    () => Object.fromEntries((forecasts.data?.forecasts ?? []).map((f) => [f.ticker, f.change_pct])),
    [forecasts.data],
  );

  let btStatus: BacktestStatus = "loading";
  if (backtest.data) btStatus = "ready";
  else if (backtest.error?.code === NO_BACKTEST) btStatus = "missing";
  else if (backtest.status === "error") btStatus = "error";

  const failed = book.status === "error" && !book.data;
  const data = book.data;
  const stop = data ? stopPct(data.limits) : undefined;

  return (
    <div className={`flex flex-col gap-[14px] h-full ${lang === "hi" ? "deva" : ""}`}>
      <PortfolioHeader
        title={t("page.portfolio")}
        pill={
          <span className="inline-flex items-center gap-1.5 text-[13px] font-bold text-skep-deep bg-skep-soft rounded-full pl-2 pr-3 py-1 truncate">
            <Icon id="i-tri" className="w-4 h-4 flex-none" />
            {t("portfolio.paperNote")}
          </span>
        }
      />
      {data && stopActive(data.limits) ? (
        <StateCard kind="error" size="banner" title={t("portfolio.stopBanner")} focusOnMount={false} />
      ) : null}

      <div className="grid grid-cols-[452px_minmax(0,1fr)] h-[214px] gap-[14px] flex-none">
        {failed ? (
          <StateCard
            kind="error"
            title={t("portfolio.bookError")}
            body={t("portfolio.bookErrorBody")}
            code={book.error?.code}
            action={{ label: t("portfolio.tryAgain"), onClick: book.refetch, icon: "refresh" }}
          />
        ) : (
          <LiveBookCard portfolio={data} stale={app.stale} />
        )}
        <BacktestCard status={btStatus} backtest={backtest.data} onRetry={backtest.refetch} />
      </div>

      {data ? <LimitMeters portfolio={data} /> : <div className="card h-[118px] flex-none" aria-hidden="true" />}

      <div className="grid grid-cols-[minmax(0,1fr)_486px] gap-[14px] flex-1 min-h-0">
        {data && (data.holdings.length > 0 || data.queued.length > 0) ? (
          <HoldingsTable
            holdings={data.holdings}
            queued={data.queued}
            cashPct={data.cash_pct}
            dayChange={dayChange}
            positionNear={data.limits.some((l) => l.key === "position" && l.state !== "ok")}
          />
        ) : data ? (
          <StateCard kind="empty" title={t("portfolio.holdEmpty")} body={t("portfolio.holdEmptyBody")} />
        ) : (
          <div className="card" aria-hidden="true" />
        )}
        <DrawdownChart
          backtest={backtest.data}
          stop={stop}
          emptyText={t(
            btStatus === "missing"
              ? "portfolio.btMissing"
              : btStatus === "error"
                ? "portfolio.btError"
                : "portfolio.chartEmpty",
          )}
        />
      </div>
    </div>
  );
}
