import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import Toast from "@/components/ui/Toast";
import { useApi } from "@/hooks/useApi";
import { type StringKey, useLang } from "@/i18n";
import type { Source, SourceView } from "@/types";
import DocumentPane from "./components/DocumentPane";
import {
  citedPages,
  cleanTicker,
  focusIndex,
  HIDDEN_TRUST,
  highlights,
  rowsFor,
  safeUrl,
  SOURCE_ID,
} from "./components/doc";
import "./components/paper.css";
import SourceMetaCard from "./components/SourceMetaCard";
import SupportSummaryCard from "./components/SupportSummaryCard";
import UsedInList, { type SwitchTarget } from "./components/UsedInList";

const KIND_KEY: Record<Source["kind"], StringKey> = {
  filing: "sources.kindFiling",
  rbi: "sources.kindRbi",
  news: "sources.kindNews",
  prices: "sources.kindPrices",
  transcript: "sources.kindTranscript",
  user: "sources.kindUser",
};

/** Keys that step through highlights (spec 06 §7): j / n next, k / p previous. */
const NEXT_KEYS = new Set(["j", "n"]);
const PREV_KEYS = new Set(["k", "p"]);

function reducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** True when a key press belongs to a text field, not to the page. */
function typing(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))
  );
}

/** Header row: back button, eyebrow and title, and the hint about yellow lines. */
function Header({
  title,
  eyebrow,
  backLabel,
  onBack,
}: {
  title: string;
  /** Null while loading or not found: no eyebrow and no hint, as there is no document yet. */
  eyebrow: string | null;
  backLabel: string;
  onBack: () => void;
}) {
  const { t } = useLang();
  const [hintBefore, hintAfter = ""] = t("sources.hint").split("{dot}");
  return (
    <div className="flex items-center justify-between gap-6 h-[56px] flex-none">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          className="w-10 h-10 rounded-full bg-white border border-line grid place-items-center flex-none"
          aria-label={backLabel}
          onClick={onBack}
        >
          <Icon id="i-back" className="w-5 h-5" />
        </button>
        <div className="min-w-0">
          {eyebrow !== null && <p className="eyebrow truncate">{eyebrow}</p>}
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight truncate">{title}</h1>
        </div>
      </div>
      {eyebrow !== null && (
        <p className="flex items-center gap-2 text-[13px] font-semibold text-muted max-w-[460px]">
          <Icon id="i-info" className="w-4 h-4 text-dost flex-none" />
          <span>
            {hintBefore}
            <span className="inline-block w-[10px] h-[10px] rounded-full bg-hl align-middle" aria-hidden="true" />
            {hintAfter}
          </span>
        </p>
      )}
    </div>
  );
}

/** Loading layout: a paper page of grey bars and three skeleton cards (spec 06 §6). */
function LoadingBody() {
  const { t } = useLang();
  return (
    <div className="mt-4 flex-1 min-h-0 grid grid-cols-[minmax(0,1fr)_400px] gap-4" aria-busy="true">
      <p className="sr-only" role="status">
        {t("sources.loading")}
      </p>
      <div className="card overflow-hidden desk p-6" aria-hidden="true">
        <div className="paper flex flex-col gap-3 pb-6">
          {[90, 100, 96, 70, 100, 84].map((w, i) => (
            <Skeleton key={i} w={`${String(w)}%`} h={14} decorative />
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-3" aria-hidden="true">
        {[230, 245, 125].map((h) => (
          <Skeleton key={h} w="100%" h={h} className="!rounded-[20px]" decorative />
        ))}
      </div>
    </div>
  );
}

/**
 * Source viewer (spec 06): the stored document with every cited passage highlighted in place, its fingerprint,
 * and every published claim that leans on it. Document text is untrusted and rendered as text only.
 */
export default function SourceViewer() {
  const { sourceId = "" } = useParams();
  const { t } = useLang();
  const navigate = useNavigate();
  const location = useLocation();
  const [search, setSearch] = useSearchParams();
  const valid = SOURCE_ID.test(sourceId);
  const api = useApi<SourceView>(valid ? `/api/sources/${sourceId}` : null);
  const view = api.data;

  const ticker = cleanTicker(search.get("ticker")) ?? view?.used_in[0]?.ticker ?? null;
  const receipt = search.get("receipt");
  const researchHref = ticker === null ? null : `/research/${encodeURIComponent(ticker)}?tab=team`;
  const back = useCallback(() => {
    if (location.key !== "default") void navigate(-1);
    else void navigate(researchHref ?? "/research");
  }, [location.key, navigate, researchHref]);
  const backLabel = ticker === null ? t("sources.backResearch") : t("sources.back", { ticker });

  const list = useMemo(() => (view ? highlights(view.pages, view.used_in, ticker) : []), [view, ticker]);
  const index = focusIndex(list, receipt);
  const focus = list.at(index);

  const setFocus = useCallback(
    (i: number) => {
      const h = list.at(i);
      if (i < 0 || !h) return;
      const next = new URLSearchParams(search);
      next.set("receipt", h.label);
      setSearch(next, { replace: true });
    },
    [list, search, setSearch],
  );

  // Scroll the focused highlight into view; on first arrival also move keyboard focus to it (spec 06 Logic 2).
  const markRef = useRef<HTMLElement>(null);
  const arrived = useRef(false);
  const focusKey = focus?.key ?? null;
  useEffect(() => {
    const mark = markRef.current;
    if (focusKey === null || !mark) return;
    mark.scrollIntoView({ block: "center", behavior: reducedMotion() ? "auto" : "smooth" });
    if (!arrived.current) {
      arrived.current = true;
      mark.focus({ preventScroll: true });
    }
  }, [focusKey]);

  // j / n and k / p step through highlights from anywhere on the page but a text field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || typing(e.target)) return;
      if (NEXT_KEYS.has(e.key)) setFocus(index + 1);
      else if (PREV_KEYS.has(e.key)) setFocus(index - 1);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [index, setFocus]);

  const [toast, setToast] = useState<{ message: string; tone: "info" | "error" } | null>(null);
  const dismiss = useCallback(() => {
    setToast(null);
  }, []);
  const copy = useCallback(
    (sha: string) => {
      Promise.resolve()
        .then(() => navigator.clipboard.writeText(sha))
        .then(
          () => {
            setToast({ message: t("sources.copied"), tone: "info" });
          },
          () => {
            setToast({ message: t("sources.copyFailed"), tone: "error" });
          },
        );
    },
    [t],
  );

  if (!view) {
    const notFound = !valid || api.error?.status === 404;
    let body = <LoadingBody />;
    if (notFound) {
      body = (
        <div className="mt-6 max-w-[560px]">
          <StateCard
            kind="empty"
            title={t("sources.notFoundTitle")}
            body={t("sources.notFoundBody")}
            action={{ label: t("sources.backResearch"), onClick: back, icon: "chev" }}
          />
        </div>
      );
    } else if (api.error) {
      body = (
        <div className="mt-6 max-w-[560px]">
          <StateCard
            kind="error"
            title={t("sources.errorTitle")}
            body={t("sources.errorBody")}
            action={{ label: t("sources.tryAgain"), onClick: api.refetch, icon: "refresh" }}
          />
        </div>
      );
    }
    return (
      <div className="h-full flex flex-col">
        <Header title={t("page.source")} eyebrow={null} backLabel={backLabel} onBack={back} />
        {body}
      </div>
    );
  }

  const { source } = view;
  const hidden = HIDDEN_TRUST.has(source.trust);
  const kind = t(KIND_KEY[source.kind]);
  const eyebrow = ticker === null ? t("sources.eyebrowNoTicker", { kind }) : t("sources.eyebrow", { kind, ticker });
  const rows = rowsFor(view.used_in, focus, ticker);
  const nextHighlight = list.length > 1 ? list.at((index + 1) % list.length) : undefined;
  const next: SwitchTarget | null = nextHighlight
    ? { highlight: nextHighlight, count: rowsFor(view.used_in, nextHighlight, ticker).length }
    : null;
  const href = safeUrl(source.url);
  const domain = source.domain || (href === null ? "" : new URL(href).hostname);

  return (
    <div className="h-full flex flex-col">
      <Header title={source.title} eyebrow={eyebrow} backLabel={backLabel} onBack={back} />
      <div className="mt-4 flex-1 min-h-0 grid grid-cols-[minmax(0,1fr)_400px] gap-4">
        {hidden ? (
          <section className="card p-6 self-start" aria-label={t("sources.docAria")}>
            <p className="text-[15px] font-bold">{t("sources.hidden")}</p>
            <Link to="/news" className="mt-2 inline-flex items-center gap-1 text-[13px] font-bold text-dost rounded-md">
              {t("sources.hiddenLink")}
              <Icon id="i-arrow" className="w-4 h-4" />
            </Link>
          </section>
        ) : (
          <DocumentPane view={view} list={list} focusIndex={index} focusRef={markRef} onFocus={setFocus} />
        )}
        <aside className="flex flex-col gap-3 min-h-0 overflow-y-auto" aria-labelledby="source-meta-title">
          <SourceMetaCard source={source} citedPages={citedPages(list)} onCopy={copy} />
          {!hidden && (
            <UsedInList
              items={rows}
              focus={focus}
              researchHref={researchHref}
              next={next}
              onFocus={(h) => {
                setFocus(list.findIndex((x) => x.key === h.key));
              }}
            />
          )}
          {!hidden && view.used_in.length > 0 && <SupportSummaryCard support={view.support} />}
          {href !== null && (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-sec mt-auto h-11 flex-none text-[15px] flex items-center justify-center gap-2"
            >
              {t("sources.openOriginal", { domain })}
              <span className="sr-only">{t("sources.newTab")}</span>
              <Icon id="i-ext" className="w-4 h-4 text-dost" />
            </a>
          )}
        </aside>
      </div>
      {toast && <Toast message={toast.message} tone={toast.tone} onDismiss={dismiss} />}
    </div>
  );
}
