/**
 * Keeps the top-bar Listen button in sync with the page's voice player (spec 18 §10).
 * The page that owns a `useSpeech` instance publishes its controls; the top bar subscribes.
 * The context's default value is the app-wide store, so the shell needs no provider; tests pass their own store.
 */
import { createContext, useContext, useEffect, useSyncExternalStore } from "react";
import type { SpeechStatus } from "./useSpeech";

/** What the top bar needs from the page's player. */
export interface ListenControl {
  status: SpeechStatus;
  toggle: () => void;
}

export interface ListenStore {
  get: () => ListenControl | null;
  set: (c: ListenControl | null) => void;
  subscribe: (fn: () => void) => () => void;
}

export function createListenStore(): ListenStore {
  let current: ListenControl | null = null;
  const subs = new Set<() => void>();
  return {
    get: () => current,
    set: (c) => {
      current = c;
      subs.forEach((fn) => {
        fn();
      });
    },
    subscribe: (fn) => {
      subs.add(fn);
      return () => {
        subs.delete(fn);
      };
    },
  };
}

export const ListenContext = createContext<ListenStore>(createListenStore());

/** The controls the current page published, or null when the page has no player. */
export function useListenControl(): ListenControl | null {
  const store = useContext(ListenContext);
  return useSyncExternalStore(store.subscribe, store.get);
}

/** Publish this page's player to the top bar while mounted. */
export function usePublishListen(control: ListenControl | null): void {
  const store = useContext(ListenContext);
  useEffect(() => {
    store.set(control);
    return () => {
      store.set(null);
    };
  }, [store, control]);
}
