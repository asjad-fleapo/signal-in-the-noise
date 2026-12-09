/**
 * `useShockStream(shockId)`: the live Market Shock pipeline (spec 11 §4–§6) on top of `useSSE`.
 * - Feeds every named event to the pure `shockReducer`; replays and duplicates change nothing.
 * - Paces `step` and `check` events for the room (600 ms / 250 ms apart); everything else applies at once.
 *   A replay (a reload, or the burst right after a reconnect) and a long backlog behind `done` skip the queue.
 * - After 3 failed reconnects, or 15 s without the stream opening, it polls `GET /api/shock/{id}` every 2 s.
 * - `done` and server `error` close the stream for good; the result is held 800 ms so the last tick is seen.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { type SSEHandlers, useSSE } from "@/hooks/useSSE";
import { apiGet } from "@/lib/api";
import type { ShockResult } from "@/types";
import {
  CHECK_GAP_MS,
  MAX_QUEUE_MS,
  OPEN_TIMEOUT_MS,
  POLL_FAILURES_MAX,
  POLL_MS,
  REPLAY_WINDOW_MS,
  RESULT_HOLD_MS,
  STEP_GAP_MS,
  TICK_MS,
} from "./components/constants";
import {
  type ShockAction,
  type ShockEventName,
  type ShockEvents,
  type ShockLiveState,
  initialShockState,
  shockReducer,
} from "./components/shockReducer";

export type ShockConn = "connecting" | "open" | "retrying" | "polling" | "closed";

export interface ShockLive extends ShockLiveState {
  conn: ShockConn;
  /** Epoch ms the run started, re-based on every `cost` event; null until known. */
  startedAt: number | null;
  /** True 800 ms after `done`, when the result screen may replace the live one. */
  resultReady: boolean;
}

export interface ShockStreamOptions {
  /** When the run started, if known (a fresh submit passes `Date.now()`, a reload the item's `received_at`). */
  startedAt?: number | null;
  /** True right after this tab submitted the item: the first events are live, not a replay. */
  fresh?: boolean;
}

/** Errors the hook raises itself when polling ends badly. */
export const POLL_FAILED_CODE = "failed";
export const POLL_NETWORK_CODE = "network";

const gapFor = (a: ShockAction): number => (a.type === "step" ? STEP_GAP_MS : a.type === "check" ? CHECK_GAP_MS : 0);

/** Live state of one shock. `shockId` null keeps the stream closed (the GET has not said "running" yet). */
export function useShockStream(shockId: string | null, opts: ShockStreamOptions = {}): ShockLive {
  const [state, setState] = useState<ShockLiveState>(initialShockState);
  const stateRef = useRef(state);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const optsStart = opts.startedAt ?? null;
  const [timedOut, setTimedOut] = useState(false);
  const [resultReady, setResultReady] = useState(false);

  const queue = useRef<ShockAction[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const lastShown = useRef({ step: 0, check: 0 });
  const replayUntil = useRef(0);
  const firstEventAt = useRef<number | null>(null);
  const fresh = opts.fresh ?? false;

  /** Reduce now. Returns false when the event changed nothing (a replayed or repeated one). */
  const apply = useCallback((a: ShockAction): boolean => {
    const next = shockReducer(stateRef.current, a);
    if (next === stateRef.current) return false;
    stateRef.current = next;
    setState(next);
    const now = Date.now();
    if (a.type === "step") lastShown.current.step = now;
    if (a.type === "check") lastShown.current.check = now;
    return true;
  }, []);

  const flush = useCallback(() => {
    clearTimeout(timer.current);
    timer.current = undefined;
    for (const a of queue.current.splice(0)) apply(a);
  }, [apply]);

  const pump = useCallback(() => {
    if (timer.current !== undefined) return;
    for (;;) {
      const head = queue.current.at(0);
      if (head === undefined) return;
      const last = head.type === "check" ? lastShown.current.check : lastShown.current.step;
      const wait = gapFor(head) === 0 ? 0 : last + gapFor(head) - Date.now();
      if (wait > 0 && shockReducer(stateRef.current, head) !== stateRef.current) {
        timer.current = setTimeout(() => {
          timer.current = undefined;
          pump();
        }, wait);
        return;
      }
      queue.current.shift();
      apply(head); // a no-op (replayed) event takes no turn in the queue
    }
  }, [apply]);

  const onEvent = useCallback(
    <K extends ShockEventName>(type: K, data: ShockEvents[K]) => {
      const now = Date.now();
      firstEventAt.current ??= now;
      const a = { type, data, at: now } as ShockAction;
      if (a.type === "cost") {
        const base = now - a.data.seconds * 1_000;
        setStartedAt((prev) => Math.min(prev ?? optsStart ?? base, base)); // never runs backwards
      }
      const replaying = now < replayUntil.current || (!fresh && now - firstEventAt.current < REPLAY_WINDOW_MS);
      if (replaying || a.type === "error") {
        flush();
        apply(a);
        return;
      }
      if (a.type === "step" || a.type === "check" || a.type === "done") {
        queue.current.push(a);
        const backlog = queue.current.reduce((ms, q) => ms + gapFor(q), 0);
        if (a.type === "done" && backlog > MAX_QUEUE_MS) flush();
        else pump();
        return;
      }
      apply(a);
    },
    [apply, flush, pump, fresh, optsStart],
  );

  const finished = state.result !== null || state.error !== null;
  const url = shockId && !timedOut && !finished ? `/api/shock/${shockId}/events` : null;
  const handlers: SSEHandlers<ShockEvents> = {
    step: (d) => onEvent("step", d),
    check: (d) => onEvent("check", d),
    receipt: (d) => onEvent("receipt", d),
    turn: (d) => onEvent("turn", d),
    diff: (d) => onEvent("diff", d),
    portfolio: (d) => onEvent("portfolio", d),
    cost: (d) => onEvent("cost", d),
    done: (d) => onEvent("done", d),
    error: (d) => onEvent("error", d),
  };
  const sse = useSSE<ShockEvents>(url, handlers);
  const open = sse.conn === "open";

  // A reconnect re-opens the stream and the server replays: skip the pacing for that burst.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open && wasOpen.current) replayUntil.current = Date.now() + REPLAY_WINDOW_MS;
    if (open) wasOpen.current = true;
  }, [open]);

  // Give up on the stream: 3 failed reconnects, or 15 s without it opening.
  const polling = sse.gaveUp || timedOut;
  useEffect(() => {
    if (open || url === null) return;
    const t = setTimeout(() => {
      setTimedOut(true);
    }, OPEN_TIMEOUT_MS);
    return () => {
      clearTimeout(t);
    };
  }, [open, url]);

  // Poll the GET while live updates are paused.
  useEffect(() => {
    if (!polling || finished || !shockId) return;
    let fails = 0;
    const ctrl = new AbortController();
    const id = setInterval(() => {
      apiGet<ShockResult>(`/api/shock/${shockId}`, { signal: ctrl.signal })
        .then((r) => {
          fails = 0;
          if (r.status === "done") onEvent("done", r);
          else if (r.status === "failed") onEvent("error", { code: POLL_FAILED_CODE, detail: "" });
        })
        .catch(() => {
          if (ctrl.signal.aborted) return;
          fails += 1;
          if (fails >= POLL_FAILURES_MAX) onEvent("error", { code: POLL_NETWORK_CODE, detail: "" });
        });
    }, POLL_MS);
    return () => {
      clearInterval(id);
      ctrl.abort();
    };
  }, [polling, finished, shockId, onEvent]);

  // A hidden tab keeps the stream; on return the queue is shown at once.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") flush();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [flush]);

  useEffect(
    () => () => {
      clearTimeout(timer.current);
    },
    [],
  );

  // Hold the last tick before the result screen.
  const hasResult = state.result !== null;
  useEffect(() => {
    if (!hasResult) return;
    const t = setTimeout(() => {
      setResultReady(true);
    }, RESULT_HOLD_MS);
    return () => {
      clearTimeout(t);
    };
  }, [hasResult]);

  const conn: ShockConn = finished
    ? "closed"
    : polling
      ? "polling"
      : sse.conn === "reconnecting"
        ? "retrying"
        : sse.conn === "closed"
          ? "closed"
          : sse.conn;
  return { ...state, conn, startedAt: startedAt ?? optsStart, resultReady };
}

/** Epoch ms, ticking every 250 ms while `running`; it stops (keeps its last value) when the run ends. */
export function useClock(running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => {
      setNow(Date.now());
    }, TICK_MS);
    return () => {
      clearInterval(id);
    };
  }, [running]);
  return now;
}

/** Whole seconds shown on the timer: the final `cost.seconds` once known, else time since `startedAt`. */
export function elapsedSeconds(now: number, startedAt: number | null, frozen: number | null): number {
  if (frozen !== null) return Math.round(frozen);
  if (startedAt === null) return 0;
  return Math.max(0, Math.floor((now - startedAt) / 1_000));
}
