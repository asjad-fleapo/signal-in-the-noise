/**
 * `useRun`: start a full run from Home and follow its progress (spec 02 §5.11, spec 20 Home row).
 * - `ask()` opens the confirmation (it states the cost); nothing is sent until `confirm(key)`.
 * - POST /api/runs with the owner's run key in `X-Run-Token` (issue #70: a run spends paid AI calls; the key
 *   is never stored) → 202 `{run_id}`, then GET /api/runs/{id}/events (SSE) counts `stock_done` and the running ₹.
 * - 409 `run_in_progress` shows "A run is already going." and starts nothing; `onBusy` lets the page find it.
 * - 401/403 (no or wrong key, runs locked) and 429 (cooldown, daily ₹ cap) start nothing and say why.
 * - A run already going when the page loads (`running`) is followed the same way.
 * - If the stream gives up, the run is polled every few seconds until it is no longer running.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useSSE } from "@/hooks/useSSE";
import { useLang } from "@/i18n";
import { apiGet, apiPost, toApiError } from "@/lib/api";
import { RUN_TOKEN_HEADER, type RunRefusal, runRefusal } from "@/lib/runRefusal";
import type { StringKey } from "@/i18n";
import type { Cost, Run } from "@/types";

/** How often to poll the run when its event stream gave up. */
export const RUN_POLL_MS = 5_000;
const BUSY_CODE = "run_in_progress";
const STILL_GOING: readonly Run["status"][] = ["queued", "running"];
const REFUSAL_TOAST: Readonly<Record<RunRefusal, StringKey>> = {
  locked: "home.toastLocked",
  badKey: "home.toastBadKey",
  cooldown: "home.toastCooldown",
  cap: "home.toastCap",
};

export interface ActiveRun {
  /** Null while the POST has not answered yet. */
  id: number | null;
  done: number;
  total: number;
  /** Running cost in ₹, once a `cost` event has arrived. */
  inr: number | null;
}

export interface RunToast {
  message: string;
  tone: "info" | "error";
}

interface RunEventMap {
  stock_start: { ticker: string; index: number; total: number };
  stock_done: { ticker: string };
  cost: Cost;
  done: { run_id: number; status: Run["status"] };
}
/** The map as a mapped type, so it fits `useSSE`'s `Record<string, unknown>` bound. */
type RunEvents = { [K in keyof RunEventMap]: RunEventMap[K] };

interface Options {
  /** A full run found running on load (GET /api/runs), or null. */
  running: Run | null;
  /** Stocks in a full run (the universe size). */
  total: number;
  /** Called when a followed run ends: refetch what it changed. */
  onFinished: () => void;
  /** Called after a 409: another run is going, so look for it. */
  onBusy: () => void;
}

export interface RunControl {
  active: ActiveRun | null;
  /** The confirmation is open: null asks for a full run, a list asks to retry those tickers. */
  pending: string[] | null | undefined;
  ask: (tickers?: string[]) => void;
  cancel: () => void;
  /** Send the run with the owner's run key. */
  confirm: (key: string) => void;
  toast: RunToast | null;
  dismissToast: () => void;
}

function fromRun(run: Run): ActiveRun {
  return { id: run.id, done: run.stocks_done, total: run.stocks_total, inr: run.cost.inr };
}

export function useRun({ running, total, onFinished, onBusy }: Options): RunControl {
  const { t } = useLang();
  const [own, setOwn] = useState<ActiveRun | null>(null);
  const [ended, setEnded] = useState<readonly number[]>([]);
  const [live, setLive] = useState<{ id: number; tickers: readonly string[]; total?: number; inr?: number } | null>(
    null,
  );
  const [pending, setPending] = useState<string[] | null | undefined>(undefined);
  const [toast, setToast] = useState<RunToast | null>(null);

  const followed = running && !ended.includes(running.id) ? fromRun(running) : null;
  const base = own ?? followed;
  const progress = base && live?.id === base.id ? live : null;
  const active: ActiveRun | null = base && {
    id: base.id,
    done: Math.max(base.done, progress?.tickers.length ?? 0),
    total: progress?.total ?? base.total,
    inr: progress?.inr ?? base.inr,
  };
  const activeId = active?.id ?? null;

  const finish = useCallback(
    (id: number, status: Run["status"]) => {
      setEnded((e) => [...e, id]);
      setOwn(null);
      setLive(null);
      setToast(
        status === "done"
          ? { message: t("home.toastDone", { id }), tone: "info" }
          : { message: t("home.toastStopped"), tone: "error" },
      );
      onFinished();
    },
    [onFinished, t],
  );

  const update = (
    id: number,
    patch: (prev: { tickers: readonly string[]; total?: number; inr?: number }) => object,
  ) => {
    setLive((prev) => {
      const cur = prev?.id === id ? prev : { id, tickers: [] };
      return { ...cur, ...patch(cur) };
    });
  };

  const sse = useSSE<RunEvents>(activeId === null ? null : `/api/runs/${String(activeId)}/events`, {
    stock_start: (d) => {
      if (activeId !== null) update(activeId, () => ({ total: d.total }));
    },
    stock_done: (d) => {
      if (activeId !== null)
        update(activeId, (p) => ({ tickers: p.tickers.includes(d.ticker) ? p.tickers : [...p.tickers, d.ticker] }));
    },
    cost: (d) => {
      if (activeId !== null) update(activeId, () => ({ inr: d.inr }));
    },
    done: (d) => {
      finish(d.run_id, d.status);
    },
  });

  const finishRef = useRef(finish);
  useEffect(() => {
    finishRef.current = finish;
  });

  useEffect(() => {
    if (!sse.gaveUp || activeId === null) return;
    const timer = setInterval(() => {
      apiGet<Run>(`/api/runs/${String(activeId)}`).then(
        (run) => {
          if (!STILL_GOING.includes(run.status)) finishRef.current(activeId, run.status);
        },
        () => undefined, // still unreachable: keep polling
      );
    }, RUN_POLL_MS);
    return () => {
      clearInterval(timer);
    };
  }, [sse.gaveUp, activeId]);

  const ask = useCallback((tickers?: string[]) => {
    setPending(tickers ?? null);
  }, []);
  const cancel = useCallback(() => {
    setPending(undefined);
  }, []);
  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  const confirm = (key: string) => {
    const tickers = pending;
    setPending(undefined);
    setOwn({ id: null, done: 0, total: tickers?.length ?? total, inr: null });
    const headers = { [RUN_TOKEN_HEADER]: key };
    apiPost<{ run_id: number }>("/api/runs", tickers ? { tickers } : {}, { headers }).then(
      ({ run_id }) => {
        setOwn((o) => o && { ...o, id: run_id });
      },
      (e: unknown) => {
        setOwn(null);
        const { code } = toApiError(e);
        const refusal = runRefusal(code);
        if (code === BUSY_CODE) {
          setToast({ message: t("home.toastBusy"), tone: "info" });
          onBusy();
        } else if (refusal) {
          setToast({ message: t(REFUSAL_TOAST[refusal]), tone: refusal === "badKey" ? "error" : "info" });
        } else {
          setToast({ message: t("home.toastFailed"), tone: "error" });
        }
      },
    );
  };

  return { active, pending, ask, cancel, confirm, toast, dismissToast };
}
