import { useRef, useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router";
import { LiveTag } from "@/components/ui/BacktestTag";
import Skeleton from "@/components/ui/Skeleton";
import StateCard from "@/components/ui/StateCard";
import { useApi } from "@/hooks/useApi";
import { useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import { apiPost } from "@/lib/api";
import { dateLong, inr } from "@/lib/format";
import type { Portfolio, StressResult } from "@/types";
import { stopActive, stopPct } from "./components/bookModel";
import CustomStress from "./components/CustomStress";
import { PORTFOLIO_PATH, STRESS_PATH } from "./components/paths";
import PortfolioHeader from "./components/PortfolioHeader";
import StressCard from "./components/StressCard";
import StressDetail from "./components/StressDetail";
import { CUSTOM_KEY, type StressRequest, selectedKey } from "./components/stressModel";

const IST_CLOCK = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" });

interface StressReport {
  as_of: string;
  results: StressResult[];
}

/**
 * What if…? (spec 16): four ready-made bad days on today's practice book, the selected one explained in three
 * steps (fall vs the stop, hardest-hit holdings, what the rule would do), and a custom what-if. The stress maths
 * and `breaches_stop` come from the API; nothing here trades, and `?key=` keeps the selection on reload.
 */
export default function WhatIf() {
  const { t, lang } = useLang();
  const app = useAppStateContext();
  const [search, setSearch] = useSearchParams();
  const report = useApi<StressReport>(STRESS_PATH);
  const book = useApi<Portfolio>(PORTFOLIO_PATH);
  const [custom, setCustom] = useState<StressResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const cardsRef = useRef<HTMLDivElement>(null);

  const results = [...(report.data?.results ?? []), ...(custom ? [custom] : [])];
  const key = selectedKey(results, search.get("key"));
  const selected = results.find((r) => r.key === key) ?? null;
  const portfolio = book.data;
  const stop = portfolio ? stopPct(portfolio.limits) : undefined;

  const select = (next: string) => {
    const params = new URLSearchParams(search);
    params.set("key", next);
    setSearch(params, { replace: true });
  };

  const run = (body: StressRequest) => {
    setBusy(true);
    setRunError(null);
    apiPost<StressResult>(STRESS_PATH, body)
      .then((result) => {
        setCustom({ ...result, key: CUSTOM_KEY });
        select(CUSTOM_KEY);
      })
      .catch(() => {
        setRunError(t("portfolio.customError"));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  /** Arrow keys move focus between the cards; Enter or Space selects (native button). */
  const onCardKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const buttons = [...(cardsRef.current?.querySelectorAll("button") ?? [])];
    const at = buttons.indexOf(e.currentTarget);
    e.preventDefault();
    buttons.at((at + (e.key === "ArrowRight" ? 1 : -1)) % buttons.length)?.focus();
  };

  const failed = (report.status === "error" && !report.data) || (book.status === "error" && !book.data);
  const ready = report.data !== null && portfolio !== null;
  const asOf = report.data?.as_of;

  return (
    <div className={`flex flex-col gap-[14px] h-full ${lang === "hi" ? "deva" : ""}`}>
      <PortfolioHeader
        title={t("page.whatIf")}
        pill={
          <span className="inline-flex items-center gap-2 text-[13px] font-bold text-wait-deep bg-mist rounded-full pl-2 pr-3 py-1 truncate">
            <LiveTag />
            {portfolio && asOf
              ? t("portfolio.wiPill", {
                  value: inr(portfolio.value),
                  time: `${dateLong(asOf, lang)}, ${IST_CLOCK.format(new Date(asOf))}`,
                })
              : t("portfolio.liveTitle")}
          </span>
        }
      />
      {portfolio && stopActive(portfolio.limits) ? (
        <StateCard kind="error" size="banner" title={t("portfolio.stopAlreadyOn")} focusOnMount={false} />
      ) : null}

      {failed ? (
        <div className="flex-1 min-h-0">
          <StateCard
            kind="error"
            title={t("portfolio.wiError")}
            code={(report.error ?? book.error)?.code}
            action={{
              label: t("portfolio.tryAgain"),
              onClick: () => {
                report.refetch();
                book.refetch();
              },
              icon: "refresh",
            }}
          />
        </div>
      ) : ready && stop !== undefined ? (
        <>
          <div
            ref={cardsRef}
            className={`grid gap-[14px] h-[132px] flex-none ${results.length > 4 ? "grid-cols-5" : "grid-cols-4"}`}
            role="group"
            aria-label={t("portfolio.cardsAria")}
          >
            {results.map((r) => (
              <StressCard
                key={r.key}
                result={r}
                stop={stop}
                selected={r.key === key}
                onSelect={() => {
                  select(r.key);
                }}
                onKeyDown={onCardKey}
              />
            ))}
          </div>
          {portfolio.holdings.length === 0 ? (
            <div className="flex-1 min-h-0">
              <StateCard kind="empty" title={t("portfolio.allCash")} />
            </div>
          ) : selected ? (
            <StressDetail result={selected} portfolio={portfolio} stop={stop} />
          ) : null}
        </>
      ) : (
        <>
          <div className="grid grid-cols-4 gap-[14px] h-[132px] flex-none">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} w="100%" h={132} className="rounded-[20px]" decorative={i > 0} />
            ))}
          </div>
          <Skeleton w="100%" h="100%" className="flex-1 min-h-0 rounded-[20px]" decorative />
        </>
      )}

      <CustomStress
        busy={busy}
        disabled={!ready || failed || app.offline || portfolio.holdings.length === 0}
        error={runError}
        onRun={run}
      />
    </div>
  );
}
