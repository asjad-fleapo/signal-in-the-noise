/**
 * `useSSE(url, handlers)`: listen to a server-sent event stream (runs and Market Shock, api-contract.md).
 * - Each handler gets its event's parsed JSON `data`. A server `event: error` goes to `handlers.error`;
 *   a dropped connection does not.
 * - On a drop it reconnects after 1, 2, 4 s (`conn: "reconnecting"`), at most 3 times in a row, then closes
 *   with `gaveUp: true` so the screen can fall back to polling (spec 20, Logic 7).
 * - The server replays past events on reconnect; events whose `id` was already seen are skipped.
 * - After `event: done` the stream is closed for good: no reconnect loop.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL } from "@/lib/api";

export type SSEConn = "connecting" | "open" | "reconnecting" | "closed";

/** Reconnect delays in ms; their count is the number of tries before giving up. */
export const SSE_RETRY_MS = [1_000, 2_000, 4_000] as const;

/** Handlers keyed by event name. `E` maps each event name to its `data` type. */
export type SSEHandlers<E> = { [K in keyof E]?: (data: E[K]) => void };

export interface SSEState {
  conn: SSEConn;
  /** True when the stream closed because reconnecting failed, not because the server said `done`. */
  gaveUp: boolean;
  /** Close the stream now and stop reconnecting. */
  close: () => void;
}

interface Snapshot {
  url: string;
  conn: SSEConn;
  gaveUp: boolean;
}

/** Parse an event's JSON data; a payload that is not JSON is passed on as the raw string. */
function parse(raw: string): unknown {
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return raw;
  }
}

/** Open `url` (an API path, or null to stay closed) and dispatch its named events to `handlers`. */
export function useSSE<E extends Record<string, unknown>>(url: string | null, handlers: SSEHandlers<E>): SSEState {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const handlersRef = useRef(handlers);
  const closeRef = useRef<() => void>(() => undefined);
  const names = Object.keys(handlers).sort().join(",");

  useEffect(() => {
    handlersRef.current = handlers;
  });

  useEffect(() => {
    if (url === null) return;
    let es: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let tries = 0;
    let lastId = -1;
    let finished = false;
    const set = (conn: SSEConn, gaveUp = false) => {
      setSnap({ url, conn, gaveUp });
    };

    const finish = (gaveUp: boolean) => {
      finished = true;
      clearTimeout(timer);
      es?.close();
      set("closed", gaveUp);
    };

    const dispatch = (name: string, ev: MessageEvent<unknown>) => {
      const id = Number.parseInt(ev.lastEventId, 10);
      if (!Number.isNaN(id)) {
        if (id <= lastId) return; // replayed after a reconnect
        lastId = id;
      }
      const handler = (handlersRef.current as Record<string, ((data: unknown) => void) | undefined>)[name];
      handler?.(typeof ev.data === "string" ? parse(ev.data) : ev.data);
      if (name === "done") finish(false);
    };

    const connect = () => {
      const source = new EventSource(`${API_URL}${url}`);
      es = source;
      source.addEventListener("open", () => {
        tries = 0;
        set("open");
      });
      for (const name of names.split(",")) {
        if (name === "" || name === "error") continue;
        source.addEventListener(name, (ev) => {
          dispatch(name, ev);
        });
      }
      if (!names.split(",").includes("done")) {
        source.addEventListener("done", (ev) => {
          dispatch("done", ev);
        });
      }
      source.addEventListener("error", (ev) => {
        if (ev instanceof MessageEvent && typeof ev.data === "string") {
          dispatch("error", ev); // the server's own `event: error`
          return;
        }
        source.close(); // take over from the browser's own retry so the backoff is ours
        if (finished) return;
        if (tries >= SSE_RETRY_MS.length) {
          finish(true);
          return;
        }
        const delay = SSE_RETRY_MS[tries];
        tries += 1;
        set("reconnecting");
        timer = setTimeout(connect, delay);
      });
    };

    closeRef.current = () => {
      finish(false);
    };
    connect();
    return () => {
      finished = true;
      clearTimeout(timer);
      es?.close();
    };
  }, [url, names]);

  const close = useCallback(() => {
    closeRef.current();
  }, []);

  if (url === null) return { conn: "closed", gaveUp: false, close };
  if (snap?.url !== url) return { conn: "connecting", gaveUp: false, close };
  return { conn: snap.conn, gaveUp: snap.gaveUp, close };
}
