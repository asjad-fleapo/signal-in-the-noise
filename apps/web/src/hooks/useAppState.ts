/**
 * Cross-screen state (spec 20, Logic 1-3): is the API reachable, are prices old, is the market closed.
 * `AppShell` calls `useAppState(market)` once and provides it; screens read it with `useAppStateContext()`
 * instead of inventing their own checks.
 * In dev builds `?state=empty|loading|error|stale|closed|offline` forces a state so every screen can be checked by hand.
 */
import { createContext, useContext, useMemo } from "react";
import { useLocation } from "react-router";
import type { MarketStrip } from "@/types";
import { useApi } from "./useApi";

export const STATE_KINDS = ["empty", "loading", "error", "stale", "closed", "offline"] as const;
export type StateKind = (typeof STATE_KINDS)[number];

/** How often the API's /health is checked while it answers. Failures back off from 1 s, so a drop shows fast. */
export const HEALTH_POLL_MS = 10_000;
/** /health must fail this many times in a row before the app calls itself offline (one blip is not an outage). */
export const OFFLINE_AFTER_FAILURES = 2;

export interface AppState {
  /** The API cannot be reached: show the offline banner and disable anything that changes data. */
  offline: boolean;
  /** Market prices are old (`MarketStrip.stale`). Never true together with `closed`. */
  stale: boolean;
  /** The market is shut; prices are the last close. */
  closed: boolean;
  /** Minutes since the market strip's `as_of` while stale, else null. */
  staleMinutes: number | null;
  /** A state forced with `?state=` in dev, else null. Screens use it for empty / loading / error. */
  forced: StateKind | null;
  /** Epoch ms of the next automatic health check while offline. */
  retryAt: number | null;
  /** Check the API again now. */
  retry: () => void;
}

/** The forced state from a query string, honoured only in dev builds. */
export function forcedState(search: string, dev: boolean = import.meta.env.DEV): StateKind | null {
  if (!dev) return null;
  const value = new URLSearchParams(search).get("state");
  return STATE_KINDS.find((k) => k === value) ?? null;
}

/** Whole minutes between `asOf` and `now`, never below zero. */
export function minutesSince(asOf: string, now: number = Date.now()): number {
  return Math.max(0, Math.floor((now - new Date(asOf).getTime()) / 60_000));
}

/** Derive the shell's state from /health, the market strip and `?state=`. Call once, in `AppShell`. */
export function useAppState(market: MarketStrip | null): AppState {
  const { search } = useLocation();
  const health = useApi<unknown>("/health", { pollMs: HEALTH_POLL_MS, giveUpMs: Infinity });
  const forced = forcedState(search);
  const { failures, retryAt, refetch } = health;

  return useMemo(() => {
    const offline = forced === "offline" || failures >= OFFLINE_AFTER_FAILURES;
    const stale = forced === "stale" || (forced !== "closed" && market?.stale === true);
    const closed = !stale && (forced === "closed" || (market !== null && !market.market_open));
    const staleMinutes = stale && market ? minutesSince(market.as_of) : null;
    return { offline, stale, closed, staleMinutes, forced, retryAt: offline ? retryAt : null, retry: refetch };
  }, [forced, failures, market, retryAt, refetch]);
}

/** Context `AppShell` fills with `useAppState`. */
export const AppStateContext = createContext<AppState | null>(null);

/** The shell's app state, for screens. Throws outside `AppShell` so a missing provider is caught early. */
export function useAppStateContext(): AppState {
  const v = useContext(AppStateContext);
  if (!v) throw new Error("useAppStateContext must be used inside <AppShell>");
  return v;
}
