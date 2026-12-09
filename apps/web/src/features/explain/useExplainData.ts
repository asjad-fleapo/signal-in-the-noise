/**
 * Data for the Explain page (spec 17 §4-6, spec 18 §4-6).
 * - Both languages are fetched on load so the EN / हिं toggle is instant.
 * - Hindi `202 explain_pending` shows the English card with a note, and polls every 3 s up to 10 times.
 * - Version safety: a card whose version differs from the research forecast is refetched, never shown for a new number.
 */
import { useEffect, useRef, useState } from "react";
import { useApi } from "@/hooks/useApi";
import type { ApiError } from "@/lib/api";
import type { Explain, Forecast, ForecastsResponse, Lang, Research } from "@/types";
import { EXPLAIN_EN, EXPLAIN_HI, FORECASTS, RESEARCH } from "./components/__fixtures__/explain";

/** Body of `202 {code: "explain_pending"}`. */
interface Pending {
  code: "explain_pending";
}
type ExplainBody = Explain | Pending;

export const PENDING_POLL_MS = 3_000;
export const PENDING_MAX_POLLS = 10;

export type ExplainStatus = "loading" | "ready" | "not_explained" | "unknown" | "error";

export interface ExplainData {
  status: ExplainStatus;
  /** The card on screen: Hindi, or English while Hindi is pending or failed. */
  card: Explain | null;
  /** The English card, for the "Listen in English" fallback. */
  english: Explain | null;
  hindiNote: "pending" | "failed" | null;
  /** Null while it loads, failed, or belongs to another forecast version. */
  research: Research | null;
  forecasts: Forecast[];
  resolvesOn: string | null;
  retry: () => void;
}

const isPending = (b: ExplainBody | null): b is Pending => b !== null && "code" in b;
const asCard = (b: ExplainBody | null): Explain | null => (b === null || isPending(b) ? null : b);

/** Spec 17 §6: unknown ticker, not explained yet, or a plain error. */
function statusForError(error: ApiError | null): ExplainStatus {
  if (error?.status !== 404) return "error";
  return error.code === "unknown_ticker" ? "unknown" : "not_explained";
}

/** Dev only: `?fixture=1` renders the HDFC Bank fixture until the Explainer API (#19) lands. Off in production builds. */
function fixtureMode(): boolean {
  return import.meta.env.DEV && new URLSearchParams(window.location.search).has("fixture");
}

export function useExplainData(ticker: string, lang: Lang): ExplainData {
  const [fixture] = useState(fixtureMode);
  const base = fixture ? null : `/api/explain/${encodeURIComponent(ticker)}`;
  const [polls, setPolls] = useState<{ key: string; asOf: string | null; n: number }>({ key: "", asOf: null, n: 0 });
  const pollCount = polls.key === ticker ? polls.n : 0;

  const en = useApi<ExplainBody>(base && `${base}?lang=en`);
  const hiWaiting = pollCount < PENDING_MAX_POLLS;
  const hi = useApi<ExplainBody>(base && `${base}?lang=hi`, {
    pollMs: hiWaiting && polls.key === ticker && polls.asOf !== null ? PENDING_POLL_MS : undefined,
  });
  const research = useApi<Research>(fixture ? null : `/api/research/${encodeURIComponent(ticker)}`);
  const list = useApi<ForecastsResponse>(fixture ? null : "/api/forecasts");

  // Count pending answers (state adjusted during render, as React recommends, not in an effect).
  if (isPending(hi.data) && hiWaiting && hi.asOf !== null && (polls.key !== ticker || hi.asOf !== polls.asOf)) {
    setPolls({ key: ticker, asOf: hi.asOf, n: pollCount + 1 });
  }
  if (!isPending(hi.data) && polls.asOf !== null && polls.key === ticker) {
    setPolls({ key: ticker, asOf: null, n: pollCount }); // Hindi arrived (or failed): stop polling
  }

  const english = asCard(en.data);
  const hindi = asCard(hi.data);
  let card: Explain | null = english;
  let hindiNote: ExplainData["hindiNote"] = null;
  if (lang === "hi") {
    if (hindi) card = hindi;
    else if (isPending(hi.data)) hindiNote = "pending";
    else if (hi.status === "error") hindiNote = "failed";
    else card = null; // still loading
  }

  // Version safety (spec 17 Logic 3): refetch both once per mismatch; an older card is never shown.
  const fresh = research.data?.forecast?.version ?? null;
  const cardIsOld = card !== null && fresh !== null && card.version < fresh;
  const tried = useRef<string | null>(null);
  const mismatchKey =
    card !== null && fresh !== null && card.version !== fresh ? `${ticker}:${card.version}:${fresh}` : null;
  const mismatch = mismatchKey !== null;
  const { refetch: refetchEn } = en;
  const { refetch: refetchHi } = hi;
  const { refetch: refetchResearch } = research;
  useEffect(() => {
    if (mismatchKey === null || tried.current === mismatchKey) return;
    tried.current = mismatchKey;
    refetchEn();
    refetchHi();
    refetchResearch();
  }, [mismatchKey, refetchEn, refetchHi, refetchResearch]);

  const main = lang === "hi" && !hindiNote ? hi : en;
  const loading = main.status === "loading" || (cardIsOld && en.status === "loading");
  let status: ExplainStatus;
  if (card && !cardIsOld) status = "ready";
  else if (loading || (main.status === "idle" && !main.error)) status = "loading";
  else if (cardIsOld) status = "not_explained";
  else status = statusForError(main.error ?? en.error);

  // `import.meta.env.DEV` folds to false in `vite build`, so the fixture module is dropped from production.
  if (import.meta.env.DEV && fixture) {
    const own = ticker === EXPLAIN_EN.ticker; // the fixture only stands in for its own stock
    return {
      status: own ? "ready" : "not_explained",
      card: own ? (lang === "hi" ? EXPLAIN_HI : EXPLAIN_EN) : null,
      english: own ? EXPLAIN_EN : null,
      hindiNote: null,
      research: own ? RESEARCH : null,
      forecasts: FORECASTS.forecasts,
      resolvesOn: FORECASTS.run.resolves_on,
      retry: () => undefined,
    };
  }

  return {
    status,
    card: status === "ready" ? card : null,
    english,
    hindiNote: status === "ready" ? hindiNote : null,
    research: mismatch ? null : research.data,
    forecasts: list.data?.forecasts ?? [],
    resolvesOn: list.data?.run.resolves_on ?? null,
    retry: () => {
      refetchEn();
      refetchHi();
      refetchResearch();
    },
  };
}
