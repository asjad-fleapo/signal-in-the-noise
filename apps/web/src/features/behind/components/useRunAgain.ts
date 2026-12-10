/**
 * `useRunAgain`: "Run all 40 again" on Behind the scenes (spec 19 §4, §6 Running).
 * - `ask()` opens the confirmation, which states the measured cost; nothing is sent until `confirm()`.
 * - `confirm()` sends one POST /api/runs (a second click while it is in flight is ignored), then follows
 *   GET /api/runs/{id}/events: `stock_done` counts "n of 40", `cost` ticks the tiles, `done` calls `onFinished`.
 * - 409 `run_in_progress` starts nothing: a toast says so and `onBusy` lets the page find the running run.
 * - 401/403 (only the owner may start a paid run, issue #70) and 429 (cooldown, daily ₹ cap) say why.
 * - A full run already going (`running`) is followed the same way; if the stream gives up, the run is polled.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useSSE } from "@/hooks/useSSE";
import { useLang } from "@/i18n";
import { apiGet, apiPost, toApiError } from "@/lib/api";
import { type RunRefusal, runRefusal } from "@/lib/runRefusal";
import type { StringKey } from "@/i18n";
import type { Cost, Run } from "@/types";

/** How often to poll the run when its event stream gave up. */
export const RUN_POLL_MS = 5_000;
const BUSY_CODE = "run_in_progress";
const STILL_GOING: readonly Run["status"][] = ["queued", "running"];
const REFUSAL_TOAST: Readonly<Record<RunRefusal, StringKey>> = {
  locked: "behind.toastLocked",
  badKey: "behind.toastBadKey",
  cooldown: "behind.toastCooldown",
  cap: "behind.toastCap",
};

interface RunEventMap {
  stock_start: { ticker: string; index: number; total: number };
  stock_done: { ticker: string };
  cost: Cost;
  done: { run_id: number; status: Run["status"] };
}
type RunEvents = { [K in keyof RunEventMap]: RunEventMap[K] };

export interface ActiveRun {
  id: number;
  done: number;
  total: number;
  /** The latest measured cost from the stream, or the run row's own cost until one arrives. */
  cost: Cost | null;
}

export interface RunToast {
  message: string;
  tone: "info" | "error";
}

interface Options {
  /** A full run found running on load (GET /api/runs), or null. */
  running: Run | null;
  /** Stocks in a full run, for the button before the stream says. */
  total: number;
  onFinished: () => void;
  onBusy: () => void;
}

export interface RunAgain {
  active: ActiveRun | null;
  /** The POST is in flight. */
  starting: boolean;
  confirming: boolean;
  ask: () => void;
  cancel: () => void;
  confirm: () => void;
  toast: RunToast | null;
  dismissToast: () => void;
}

interface Live {
  id: number;
  tickers: readonly string[];
  total?: number;
  cost?: Cost;
}

export function useRunAgain({ running, total, onFinished, onBusy }: Options): RunAgain {
  const { t } = useLang();
  const [ownId, setOwnId] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const inFlight = useRef(false);
  const [ended, setEnded] = useState<readonly number[]>([]);
  const [live, setLive] = useState<Live | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [toast, setToast] = useState<RunToast | null>(null);

  const followed = running && !ended.includes(running.id) ? running : null;
  const id = ownId ?? followed?.id ?? null;
  const progress = live?.id === id ? live : null;
  const active: ActiveRun | null =
    id === null
      ? null
      : {
          id,
          done: Math.max(followed?.id === id ? followed.stocks_done : 0, progress?.tickers.length ?? 0),
          total: progress?.total ?? (followed?.id === id ? followed.stocks_total : total),
          cost: progress?.cost ?? (followed?.id === id ? followed.cost : null),
        };

  const finish = useCallback(
    (runId: number, status: Run["status"]) => {
      setEnded((e) => [...e, runId]);
      setOwnId(null);
      setLive(null);
      setToast(
        status === "done"
          ? { message: t("behind.toastDone", { id: runId }), tone: "info" }
          : { message: t("behind.toastStopped"), tone: "error" },
      );
      onFinished();
    },
    [onFinished, t],
  );

  const update = (runId: number, patch: (prev: Live) => Partial<Live>) => {
    setLive((prev) => {
      const cur: Live = prev?.id === runId ? prev : { id: runId, tickers: [] };
      return { ...cur, ...patch(cur) };
    });
  };

  const sse = useSSE<RunEvents>(id === null ? null : `/api/runs/${String(id)}/events`, {
    stock_start: (d) => {
      if (id !== null) update(id, () => ({ total: d.total }));
    },
    stock_done: (d) => {
      if (id !== null)
        update(id, (p) => ({ tickers: p.tickers.includes(d.ticker) ? p.tickers : [...p.tickers, d.ticker] }));
    },
    cost: (d) => {
      if (id !== null) update(id, () => ({ cost: d }));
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
    if (!sse.gaveUp || id === null) return;
    const timer = setInterval(() => {
      apiGet<Run>(`/api/runs/${String(id)}`).then(
        (run) => {
          if (!STILL_GOING.includes(run.status)) finishRef.current(id, run.status);
        },
        () => undefined, // still unreachable: keep polling
      );
    }, RUN_POLL_MS);
    return () => {
      clearInterval(timer);
    };
  }, [sse.gaveUp, id]);

  const ask = useCallback(() => {
    setConfirming(true);
  }, []);
  const cancel = useCallback(() => {
    setConfirming(false);
  }, []);
  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  const confirm = () => {
    setConfirming(false);
    if (inFlight.current || id !== null) return; // one run at a time, even on a double click
    inFlight.current = true;
    setStarting(true);
    apiPost<{ run_id: number }>("/api/runs", {})
      .then(
        ({ run_id }) => {
          setOwnId(run_id);
        },
        (e: unknown) => {
          const { code } = toApiError(e);
          const refusal = runRefusal(code);
          if (code === BUSY_CODE) {
            setToast({ message: t("behind.toastBusy"), tone: "info" });
            onBusy();
          } else if (refusal) {
            setToast({ message: t(REFUSAL_TOAST[refusal]), tone: "info" });
          } else {
            setToast({ message: t("behind.toastFailed"), tone: "error" });
          }
        },
      )
      .finally(() => {
        inFlight.current = false;
        setStarting(false);
      });
  };

  return { active, starting, confirming, ask, cancel, confirm, toast, dismissToast };
}
