import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { API_URL } from "@/lib/api";
import { SSE_RETRY_MS, useSSE } from "./useSSE";

/** Minimal stand-in for the browser's EventSource that tests drive by hand. */
class FakeEventSource extends EventTarget {
  static all: FakeEventSource[] = [];
  closed = false;
  constructor(public url: string) {
    super();
    FakeEventSource.all.push(this);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.dispatchEvent(new Event("open"));
  }
  emit(name: string, data: unknown, id?: number) {
    const raw = typeof data === "string" ? data : JSON.stringify(data);
    this.dispatchEvent(new MessageEvent(name, { data: raw, lastEventId: id === undefined ? "" : String(id) }));
  }
  drop() {
    this.dispatchEvent(new Event("error"));
  }
}

const latest = () => {
  const es = FakeEventSource.all.at(-1);
  if (!es) throw new Error("no EventSource opened");
  return es;
};

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

interface RunEvents extends Record<string, unknown> {
  stock_done: { ticker: string; p_yes: number };
  error: { ticker: string | null; code: string };
  done: { run_id: number };
}

beforeEach(() => {
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useSSE", () => {
  it("stays closed without a url", () => {
    const { result } = renderHook(() => useSSE(null, {}));
    expect(result.current.conn).toBe("closed");
    expect(FakeEventSource.all).toHaveLength(0);
  });

  it("connects, opens and hands parsed named events to their handlers", () => {
    const onStock = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() =>
      useSSE<RunEvents>("/api/runs/7/events", { stock_done: onStock, error: onError }),
    );
    expect(result.current.conn).toBe("connecting");
    expect(latest().url).toBe(`${API_URL}/api/runs/7/events`);

    act(() => {
      latest().open();
    });
    expect(result.current.conn).toBe("open");

    act(() => {
      latest().emit("stock_done", { ticker: "ITC", p_yes: 41 });
      latest().emit("error", { ticker: "ITC", code: "llm_timeout" });
    });
    expect(onStock).toHaveBeenCalledWith({ ticker: "ITC", p_yes: 41 });
    expect(onError).toHaveBeenCalledWith({ ticker: "ITC", code: "llm_timeout" });
    expect(result.current.conn).toBe("open"); // a server error event is not a dropped connection
  });

  it("passes a payload that is not JSON through as text", () => {
    const onStock = vi.fn();
    renderHook(() => useSSE<RunEvents>("/s", { stock_done: onStock }));
    act(() => {
      latest().emit("stock_done", "not json");
    });
    expect(onStock).toHaveBeenCalledWith("not json");
  });

  it("uses the newest handler without reconnecting", () => {
    const first = vi.fn();
    const second = vi.fn();
    const { rerender } = renderHook(({ h }) => useSSE<RunEvents>("/s", { stock_done: h }), {
      initialProps: { h: first },
    });
    rerender({ h: second });
    act(() => {
      latest().emit("stock_done", { ticker: "TCS", p_yes: 50 });
    });
    expect(second).toHaveBeenCalledTimes(1);
    expect(first).not.toHaveBeenCalled();
    expect(FakeEventSource.all).toHaveLength(1);
  });

  it("reconnects after a drop with backoff and skips replayed events", async () => {
    const onStock = vi.fn();
    const { result } = renderHook(() => useSSE<RunEvents>("/s", { stock_done: onStock }));
    act(() => {
      latest().open();
      latest().emit("stock_done", { ticker: "A", p_yes: 1 }, 0);
      latest().emit("stock_done", { ticker: "B", p_yes: 2 }, 1);
      latest().drop();
    });
    expect(result.current.conn).toBe("reconnecting");
    expect(FakeEventSource.all[0]?.closed).toBe(true);

    await advance(SSE_RETRY_MS[0]);
    expect(FakeEventSource.all).toHaveLength(2);
    act(() => {
      latest().open();
      latest().emit("stock_done", { ticker: "A", p_yes: 1 }, 0); // replayed
      latest().emit("stock_done", { ticker: "B", p_yes: 2 }, 1); // replayed
      latest().emit("stock_done", { ticker: "C", p_yes: 3 }, 2);
    });
    expect(result.current.conn).toBe("open");
    expect(onStock.mock.calls.map(([d]) => (d as { ticker: string }).ticker)).toEqual(["A", "B", "C"]);
  });

  it("gives up after 3 failed reconnects so the screen can poll instead", async () => {
    const { result } = renderHook(() => useSSE("/s", {}));
    act(() => {
      latest().drop();
    });
    for (const ms of SSE_RETRY_MS) {
      expect(result.current.conn).toBe("reconnecting");
      await advance(ms);
      act(() => {
        latest().drop();
      });
    }
    expect(FakeEventSource.all).toHaveLength(1 + SSE_RETRY_MS.length);
    expect(result.current.conn).toBe("closed");
    expect(result.current.gaveUp).toBe(true);
    await advance(60_000);
    expect(FakeEventSource.all).toHaveLength(1 + SSE_RETRY_MS.length);
  });

  it("closes for good after `done`, with no reconnect loop", async () => {
    const onDone = vi.fn();
    const { result } = renderHook(() => useSSE<RunEvents>("/s", { done: onDone }));
    act(() => {
      latest().open();
      latest().emit("done", { run_id: 7 });
    });
    expect(onDone).toHaveBeenCalledWith({ run_id: 7 });
    expect(result.current.conn).toBe("closed");
    expect(result.current.gaveUp).toBe(false);
    expect(latest().closed).toBe(true);
    act(() => {
      latest().drop(); // the browser reports the closed socket
    });
    await advance(60_000);
    expect(FakeEventSource.all).toHaveLength(1);
  });

  it("closes on `done` even without a done handler", () => {
    const { result } = renderHook(() => useSSE("/s", {}));
    act(() => {
      latest().emit("done", {});
    });
    expect(result.current.conn).toBe("closed");
  });

  it("closes when the caller asks and on unmount", () => {
    const { result, unmount } = renderHook(() => useSSE("/s", {}));
    act(() => {
      result.current.close();
    });
    expect(result.current.conn).toBe("closed");
    expect(latest().closed).toBe(true);

    const second = renderHook(() => useSSE("/t", {}));
    second.unmount();
    expect(latest().closed).toBe(true);
    unmount();
  });
});
