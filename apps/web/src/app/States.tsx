import type { ReactNode } from "react";
import Skeleton from "@/components/ui/Skeleton";
import StateCard from "@/components/ui/StateCard";
import type { StateKind } from "@/hooks/useAppState";
import { useLang, type StringKey } from "@/i18n";

/** Sample values for the reference copy. Real screens fill these from the API. */
const SAMPLE = { ticker: "ITC", done: 12, total: 40, rest: 39, minutes: 47, time: "15:30", next: "Thu 10 Dec" };
const noop = () => undefined;

function Tile({ n, kind, label, children }: { n: number; kind: StateKind; label: StringKey; children: ReactNode }) {
  const { t } = useLang();
  return (
    <li className="flex flex-col min-h-0 rounded-[20px] bg-white border border-line p-3 gap-2">
      <p className="flex justify-between text-[12px] font-extrabold text-muted">
        <span>
          {n} {t(label)}
        </span>
        <code>{kind}</code>
      </p>
      <div className="flex-1 min-h-0">{children}</div>
    </li>
  );
}

/** Dev-only reference sheet (spec 20, frame 20-states): the six states drawn by the real `StateCard`. */
export default function States() {
  const { t } = useLang();
  return (
    <div className="h-full flex flex-col gap-3">
      <header>
        <h1 className="text-[26px] font-extrabold tracking-tight leading-tight">{t("state.sheetTitle")}</h1>
        <p className="text-[13.5px] text-muted font-medium">{t("state.sheetIntro")}</p>
      </header>
      <ul className="grid grid-cols-3 grid-rows-2 gap-3 flex-1 min-h-0">
        <Tile n={1} kind="empty" label="state.kindEmpty">
          <StateCard
            kind="empty"
            title={t("state.emptyTitle")}
            body={t("state.emptyBody")}
            action={{ label: t("state.emptyAction"), onClick: noop, icon: "play" }}
          />
        </Tile>
        <Tile n={2} kind="loading" label="state.kindLoading">
          <StateCard
            kind="loading"
            title={t("state.loadingTitle", SAMPLE)}
            progress={{
              done: SAMPLE.done,
              total: SAMPLE.total,
              now: t("state.loadingNow", { ...SAMPLE, ticker: "Reliance", agent: "Bear" }),
            }}
            action={{ label: t("state.loadingAction", SAMPLE), onClick: noop }}
          >
            <Skeleton w="100%" h={14} decorative />
            <Skeleton w="70%" h={14} decorative />
          </StateCard>
        </Tile>
        <Tile n={3} kind="error" label="state.kindError">
          <StateCard
            kind="error"
            title={t("state.errorTitle", SAMPLE)}
            body={t("state.errorBody", SAMPLE)}
            code="llm_timeout"
            action={{ label: t("state.errorRetry", SAMPLE), onClick: noop, icon: "refresh" }}
            secondary={{ label: t("state.errorSee", SAMPLE), onClick: noop }}
            focusOnMount={false}
          />
        </Tile>
        <Tile n={4} kind="stale" label="state.kindStale">
          <StateCard
            kind="stale"
            title={t("state.staleTitle", SAMPLE)}
            body={t("state.staleBody", { time: "14:43" })}
            action={{ label: t("state.staleAction"), onClick: noop, icon: "refresh" }}
          >
            <p className="text-[12.5px] font-semibold">{t("state.staleGuard")}</p>
          </StateCard>
        </Tile>
        <Tile n={5} kind="closed" label="state.kindClosed">
          <StateCard
            kind="closed"
            title={t("state.closedTitle", SAMPLE)}
            body={t("state.closedBody", SAMPLE)}
            action={{ label: t("state.closedAction"), onClick: noop, icon: "chev" }}
          />
        </Tile>
        <Tile n={6} kind="offline" label="state.kindOffline">
          <StateCard
            kind="offline"
            title={t("state.offlineTitle")}
            works={t("state.offlineWorks")}
            paused={t("state.offlinePaused")}
            action={{ label: t("state.offlineAction"), onClick: noop, icon: "refresh" }}
            retryInSeconds={8}
            focusOnMount={false}
          />
        </Tile>
      </ul>
    </div>
  );
}
