import { useEffect, useMemo, useRef } from "react";
import { useSearchParams } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import { useApi } from "@/hooks/useApi";
import { useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import type { FeedResponse } from "@/types";
import AddItemModal from "./components/AddItemModal";
import {
  FEED_PATH,
  FEED_POLL_MS,
  type TrustFilterValue,
  countItems,
  parseTicker,
  parseTrust,
  visibleItems,
} from "./components/feed";
import FeedList from "./components/FeedList";
import TrustFilter from "./components/TrustFilter";
import TrustLadder from "./components/TrustLadder";

const SKELETON_ROWS = 6;

/**
 * Frame 08 "Is this news real?" with frame 09's add-item modal on `?add=1`. Filters live only in the URL
 * (`?trust=`, `?ticker=`), so a judge can be sent a link. The list refetches when the window regains focus
 * and when the page is opened again after a shock, so new rows appear without a manual reload.
 */
export default function NewsCheck() {
  const { t } = useLang();
  const { forced } = useAppStateContext();
  const [params, setParams] = useSearchParams();
  const trust = parseTrust(params.get("trust"));
  const ticker = parseTicker(params.get("ticker"));
  const adding = params.get("add") === "1";
  const addButton = useRef<HTMLButtonElement>(null);
  const wasAdding = useRef(adding);

  const feed = useApi<FeedResponse>(FEED_PATH, { pollMs: FEED_POLL_MS });
  const { refetch } = feed;
  useEffect(() => {
    window.addEventListener("focus", refetch);
    return () => {
      window.removeEventListener("focus", refetch);
    };
  }, [refetch]);

  // Closing the modal puts focus back on the page button, even when the page was opened at `?add=1`.
  useEffect(() => {
    if (wasAdding.current && !adding) addButton.current?.focus();
    wasAdding.current = adding;
  }, [adding]);

  const setParam = (key: string, value: string | null, replace = false) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value === null) next.delete(key);
        else next.set(key, value);
        return next;
      },
      { replace },
    );
  };

  const data = forced === "loading" ? null : feed.data;
  const items = useMemo(() => (forced === "empty" ? [] : (data?.items ?? [])), [data, forced]);
  const counts = useMemo(() => {
    if (!data) return null;
    return ticker === null && forced !== "empty" ? data.counts : countItems(visibleItems(items, "all", ticker));
  }, [data, items, ticker, forced]);
  const rows = useMemo(() => visibleItems(items, trust, ticker), [items, trust, ticker]);
  const failed = forced === "error" || (feed.status === "error" && feed.data === null);
  // The API failed but the last good list is still on screen: say so above it (spec 20).
  const stale = !failed && feed.status === "error" && feed.fromCache;

  const openAdd = () => {
    setParam("add", "1");
  };

  return (
    <div className="h-full flex flex-col gap-3">
      <header className="flex items-end justify-between gap-4 h-[50px] flex-none">
        <div className="min-w-0">
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight">
            <span className="eyebrow !text-[12.5px] flex items-center gap-1.5">
              <Icon id="t-feed" className="w-3.5 h-3.5" />
              {t("news.eyebrow")}
            </span>
            <span className="block">{t("page.news")}</span>
          </h1>
        </div>
        <p className="flex-1 text-[14px] font-semibold text-muted pb-1 truncate">{t("news.helper")}</p>
        <button
          ref={addButton}
          type="button"
          className="btn-go h-12 px-5 text-[16px] flex items-center gap-2 flex-none"
          onClick={openAdd}
        >
          <Icon id="i-plus" className="w-5 h-5" />
          {t("news.addButton")}
        </button>
      </header>

      <TrustFilter
        counts={failed ? null : counts}
        value={trust}
        onChange={(v: TrustFilterValue) => {
          setParam("trust", v === "all" ? null : v);
        }}
      />

      {ticker && (
        <p className="text-[13.5px] font-bold flex items-center gap-2 flex-none">
          {t("news.tickerFilter", { ticker })}
          <button
            type="button"
            className="underline text-dost-deep"
            onClick={() => {
              setParam("ticker", null);
            }}
          >
            {t("news.clearTicker")}
          </button>
        </p>
      )}

      {stale && (
        <StateCard
          kind="error"
          title={t("news.error")}
          code={feed.error?.code}
          size="banner"
          focusOnMount={false}
          action={{ label: t("news.tryAgain"), onClick: refetch, icon: "refresh" }}
        />
      )}

      <div className="flex-1 min-h-0">
        {failed ? (
          <StateCard
            kind="error"
            title={t("news.error")}
            code={feed.error?.code}
            size="panel"
            action={{ label: t("news.tryAgain"), onClick: refetch, icon: "refresh" }}
          />
        ) : data === null ? (
          <div className="flex flex-col gap-2" role="status" aria-label={t("news.loadingAria")}>
            {Array.from({ length: SKELETON_ROWS }, (_, i) => (
              <Skeleton key={i} h={86} />
            ))}
          </div>
        ) : items.length === 0 ? (
          <StateCard
            kind="empty"
            title={t("news.emptyAll")}
            size="panel"
            action={{ label: t("news.addButton"), onClick: openAdd, icon: "chev" }}
          />
        ) : rows.length === 0 ? (
          <StateCard
            kind="empty"
            title={t("news.emptyFiltered")}
            size="panel"
            action={{
              label: t("news.showAll"),
              onClick: () => {
                setParam("trust", null);
              },
            }}
          />
        ) : (
          <FeedList items={rows} />
        )}
      </div>

      <TrustLadder />

      {adding && (
        <AddItemModal
          open
          onClose={() => {
            setParam("add", null, true);
          }}
        />
      )}
    </div>
  );
}
