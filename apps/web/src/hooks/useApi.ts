/**
 * `useApi(path)`: the one way a screen GETs data (spec 20, Logic 7-8).
 * - status `idle | loading | ready | error`; old data stays on screen while a refetch runs.
 * - network and 5xx failures retry by themselves after 1, 2, 4, 8 s, then every 15 s, and stop after 5 minutes.
 * - every success is cached in sessionStorage; when a fetch fails the last good answer is returned with
 *   `fromCache: true` and `asOf`, so the screen can add an "as of 15:30" tag instead of going blank.
 */
import { useCallback, useEffect, useState } from "react";
import { type ApiError, apiGet, isRetryable, readCache, toApiError, writeCache } from "@/lib/api";

export type ApiStatus = "idle" | "loading" | "ready" | "error";

/** First retries, in ms; after these the hook retries every `BACKOFF_STEADY_MS`. */
export const BACKOFF_MS = [1_000, 2_000, 4_000, 8_000] as const;
export const BACKOFF_STEADY_MS = 15_000;
/** Stop retrying by itself after failing this long, and wait for `refetch()`. */
export const GIVE_UP_MS = 5 * 60_000;

/** Delay before retry number `attempt` (0-based), or null once `failingForMs` has passed `giveUpMs`. */
export function nextDelay(attempt: number, failingForMs: number, giveUpMs = GIVE_UP_MS): number | null {
  if (failingForMs >= giveUpMs) return null;
  return BACKOFF_MS[attempt] ?? BACKOFF_STEADY_MS;
}

export interface UseApiOptions {
  /** Refetch this often after a success (ms). Off by default. */
  pollMs?: number;
  /** Override the 5-minute give-up; `Infinity` keeps retrying (the health check). */
  giveUpMs?: number;
}

export interface ApiState<T> {
  status: ApiStatus;
  /** Fresh data, or the last good data when the latest fetch failed (then `fromCache` is true). */
  data: T | null;
  error: ApiError | null;
  /** True when `data` is not from the latest fetch: it came from memory or sessionStorage after a failure. */
  fromCache: boolean;
  /** ISO time `data` was fetched. */
  asOf: string | null;
  /** Consecutive failures since the last success. */
  failures: number;
  /** Epoch ms of the next automatic retry, or null when none is scheduled. */
  retryAt: number | null;
  /** Fetch again now (also restarts the backoff after it gave up). */
  refetch: () => void;
}

interface Snapshot<T> {
  key: string;
  status: "ready" | "error";
  data: T | null;
  error: ApiError | null;
  fromCache: boolean;
  asOf: string | null;
  failures: number;
  retryAt: number | null;
}

/** GET `path` (null = don't fetch yet) with retry, cache and optional polling. */
export function useApi<T>(path: string | null, { pollMs, giveUpMs = GIVE_UP_MS }: UseApiOptions = {}): ApiState<T> {
  const [nonce, setNonce] = useState(0);
  const [snap, setSnap] = useState<Snapshot<T> | null>(null);
  const refetch = useCallback(() => {
    setNonce((n) => n + 1);
  }, []);
  const key = path === null ? null : `${path}#${String(nonce)}`;

  useEffect(() => {
    if (path === null || key === null) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ctrl = new AbortController();
    let failures = 0;
    let failingSince = 0;

    const load = async () => {
      try {
        const data = await apiGet<T>(path, { signal: ctrl.signal });
        if (!alive) return;
        const at = new Date();
        writeCache(path, data, at);
        failures = 0;
        setSnap({
          key,
          status: "ready",
          data,
          error: null,
          fromCache: false,
          asOf: at.toISOString(),
          failures: 0,
          retryAt: null,
        });
        if (pollMs) timer = setTimeout(() => void load(), pollMs);
      } catch (e: unknown) {
        if (!alive) return;
        const error = toApiError(e);
        const now = Date.now();
        if (failures === 0) failingSince = now;
        const delay = isRetryable(error) ? nextDelay(failures, now - failingSince, giveUpMs) : null;
        failures += 1;
        const count = failures;
        setSnap((prev) => {
          const kept = prev?.key.startsWith(`${path}#`) && prev.data !== null ? prev : null;
          const cached = kept ? null : readCache<T>(path);
          const data = kept ? kept.data : (cached?.data ?? null);
          return {
            key,
            status: "error",
            data,
            error,
            fromCache: data !== null,
            asOf: kept ? kept.asOf : (cached?.at ?? null),
            failures: count,
            retryAt: delay === null ? null : now + delay,
          };
        });
        if (delay !== null) timer = setTimeout(() => void load(), delay);
      }
    };

    void load();
    return () => {
      alive = false;
      ctrl.abort();
      clearTimeout(timer);
    };
  }, [path, key, pollMs, giveUpMs]);

  if (path === null) {
    return {
      status: "idle",
      data: null,
      error: null,
      fromCache: false,
      asOf: null,
      failures: 0,
      retryAt: null,
      refetch,
    };
  }
  if (snap?.key !== key) {
    // A new path starts empty; a refetch of the same path keeps the old data on screen while it loads.
    const same = snap?.key.startsWith(`${path}#`) ? snap : null;
    return {
      status: "loading",
      data: same?.data ?? null,
      error: null,
      fromCache: same?.fromCache ?? false,
      asOf: same?.asOf ?? null,
      failures: same?.failures ?? 0,
      retryAt: null,
      refetch,
    };
  }
  return { ...snap, refetch };
}
