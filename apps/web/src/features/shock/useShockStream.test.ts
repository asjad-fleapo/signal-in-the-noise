import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SSE_RETRY_MS } from "@/hooks/useSSE";
import { API_URL } from "@/lib/api";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import { OPEN_TIMEOUT_MS, POLL_MS, RESULT_HOLD_MS, STEP_GAP_MS } from "./components/constants";
import { FakeEventSource, latestSource } from "./components/__fixtures__/fakeEventSource";
import { FAKE_FRAUD, RATE_HIKE, cost, finalResult } from "./components/__fixtures__/shockEvents";
import { elapsedSeconds, useClock, useShockStream } from "./useShockStream";

const ID = "shk_0003";

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function emit(fn: () => void) {
  act(fn);
}

beforeEach(() => {
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  cleanup(); // unmount before un-stubbing, so a late effect never meets a missing EventSource
  vi.unstubAllGlobals();
});

const turnIds = (r: { current: ReturnType<typeof useShockStream> }) =>
  Object.values(r.current.turns).flatMap((ts) => ts.map((t) => t.id));

describe("useShockStream", () => {
  it("stays closed without an id", () => {
    const { result } = renderHook(() => useShockStream(null));
    expect(FakeEventSource.all).toHaveLength(0);
    expect(result.current.conn).toBe("closed");
  });

  it("opens the shock's event stream and paces steps 600 ms apart on a fresh run", async () => {
    const { result } = renderHook(() => useShockStream(ID, { fresh: true, startedAt: Date.now() }));
    const es = latestSource();
    expect(es.url).toBe(`${API_URL}/api/shock/${ID}/events`);
    expect(result.current.conn).toBe("connecting");
    emit(() => {
      es.open();
      es.play(RATE_HIKE, 0, 3); // received active, received done, scan active
    });
    expect(result.current.conn).toBe("open");
    expect(result.current.steps.received.state).toBe("active");
    await advance(STEP_GAP_MS);
    expect(result.current.steps.received.state).toBe("done");
    expect(result.current.steps.scan.state).toBe("pending");
    await advance(STEP_GAP_MS);
    expect(result.current.steps.scan.state).toBe("active");
  });

  it("applies turns and costs at once, even behind queued steps, and re-bases the timer", () => {
    const t0 = Date.now();
    const { result } = renderHook(() => useShockStream(ID, { fresh: true, startedAt: t0 }));
    const es = latestSource();
    emit(() => {
      es.open();
      es.play(RATE_HIKE, 0, 2);
      es.emit("cost", cost(3, 0.6, 30));
    });
    expect(result.current.cost?.llm_calls).toBe(3);
    expect(result.current.startedAt).toBe(t0 - 30_000);
    emit(() => {
      es.emit("cost", cost(4, 0.7, 1)); // would move the timer backwards: ignored
    });
    expect(result.current.startedAt).toBe(t0 - 30_000);
    expect(result.current.cost?.llm_calls).toBe(4);
  });

  it("a reload replays the whole run at once, holds the result 800 ms, and closes the stream", async () => {
    const { result } = renderHook(() => useShockStream(ID));
    const es = latestSource();
    emit(() => {
      es.open();
      es.play(RATE_HIKE);
    });
    expect(result.current.steps.risk.state).toBe("done");
    expect(result.current.result).toEqual(finalResult(RATE_HIKE));
    expect(result.current.conn).toBe("closed");
    expect(es.closed).toBe(true);
    expect(result.current.resultReady).toBe(false);
    await advance(RESULT_HOLD_MS);
    expect(result.current.resultReady).toBe(true);
    await advance(10_000);
    expect(FakeEventSource.all).toHaveLength(1); // no reconnect after done
  });

  it("flushes the queue when done arrives behind more than 2 s of steps", () => {
    const { result } = renderHook(() => useShockStream(ID, { fresh: true }));
    const es = latestSource();
    emit(() => {
      es.open();
      es.play(FAKE_FRAUD);
    });
    expect(result.current.steps.verify.state).toBe("fail");
    expect(result.current.result?.outcome).toBe("rejected");
  });

  it("reconnects after a drop with no duplicate bubbles or checks", async () => {
    const { result } = renderHook(() => useShockStream(ID));
    const first = latestSource();
    const cut = RATE_HIKE.findIndex((e) => e.event === "turn" && e.data.turn.id === "t_hdfc_skep_1");
    emit(() => {
      first.open();
      first.play(RATE_HIKE, 0, cut);
    });
    const ids = turnIds(result);
    emit(() => {
      first.drop();
    });
    expect(result.current.conn).toBe("retrying");
    expect(turnIds(result)).toEqual(ids); // everything stays on screen
    await advance(SSE_RETRY_MS[0]);
    const second = latestSource();
    expect(second).not.toBe(first);
    emit(() => {
      second.open();
      second.play(RATE_HIKE, 0, cut + 3); // the server replays from the start, then goes on
    });
    expect(result.current.conn).toBe("open");
    await advance(10_000);
    expect(turnIds(result)).toEqual(["t_hdfc_bear_1", "t_hdfc_skep_1", "t_hdfc_bull_1"]);
    expect(result.current.steps.verify.checks).toHaveLength(3);
  });

  it("a replay without event ids is still a no-op thanks to keyed upserts", async () => {
    const { result } = renderHook(() => useShockStream(ID));
    const es = latestSource();
    const all = () => {
      for (const e of RATE_HIKE.slice(0, 20)) es.emit(e.event, e.data);
    };
    emit(() => {
      es.open();
      all();
    });
    const before = result.current;
    emit(all);
    await advance(10_000);
    expect(result.current.steps).toEqual(before.steps);
    expect(result.current.receipts).toHaveLength(1);
  });

  it("after 3 failed reconnects it polls the GET every 2 s and renders the result when done", async () => {
    const running = { ...finalResult(RATE_HIKE), status: "running" as const };
    let answer: unknown = running;
    mockFetch({ [`/api/shock/${ID}`]: () => jsonResponse(answer) });
    const { result } = renderHook(() => useShockStream(ID));
    emit(() => {
      latestSource().drop();
    });
    for (const ms of SSE_RETRY_MS) {
      await advance(ms);
      emit(() => {
        latestSource().drop();
      });
    }
    expect(result.current.conn).toBe("polling");
    await advance(POLL_MS);
    expect(result.current.result).toBeNull();
    answer = finalResult(RATE_HIKE);
    await advance(POLL_MS);
    expect(result.current.result?.outcome).toBe("changed");
    expect(result.current.conn).toBe("closed");
  });

  it("falls back to polling when the stream has not opened for 15 s; a failed run becomes an error", async () => {
    mockFetch({ [`/api/shock/${ID}`]: () => jsonResponse({ ...finalResult(RATE_HIKE), status: "failed" }) });
    const { result } = renderHook(() => useShockStream(ID));
    await advance(OPEN_TIMEOUT_MS);
    expect(result.current.conn).toBe("polling");
    expect(latestSource().closed).toBe(true);
    await advance(POLL_MS);
    expect(result.current.error?.code).toBe("failed");
    expect(result.current.conn).toBe("closed");
  });

  it("shows the error card after 3 failed polls in a row (the API is down)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("down"))),
    );
    const { result } = renderHook(() => useShockStream(ID));
    await advance(OPEN_TIMEOUT_MS);
    await advance(POLL_MS * 2);
    expect(result.current.error).toBeNull();
    await advance(POLL_MS);
    expect(result.current.error?.code).toBe("network");
  });

  it("a server error event stops everything and closes the stream", () => {
    const { result } = renderHook(() => useShockStream(ID, { fresh: true }));
    const es = latestSource();
    emit(() => {
      es.open();
      es.play(RATE_HIKE, 0, 2);
      es.emit("error", { code: "llm_timeout", detail: "The model took too long." });
    });
    expect(result.current.steps.received.state).toBe("done"); // the queue was flushed first
    expect(result.current.error).toEqual({ code: "llm_timeout", detail: "The model took too long." });
    expect(result.current.conn).toBe("closed");
    expect(es.closed).toBe(true);
  });

  it("shows queued steps at once when the tab becomes visible again", () => {
    const { result } = renderHook(() => useShockStream(ID, { fresh: true }));
    const es = latestSource();
    emit(() => {
      es.open();
      es.play(RATE_HIKE, 0, 8); // through "scan done"
    });
    expect(result.current.steps.scan.state).toBe("pending");
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    emit(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(result.current.steps.scan.state).toBe("pending");
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    emit(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(result.current.steps.scan.state).toBe("done");
  });
});

describe("timer helpers", () => {
  it("elapsedSeconds: frozen wins, unknown start is 0, never negative", () => {
    expect(elapsedSeconds(10_000, 0, 38.4)).toBe(38);
    expect(elapsedSeconds(10_000, null, null)).toBe(0);
    expect(elapsedSeconds(10_000, 0, null)).toBe(10);
    expect(elapsedSeconds(0, 5_000, null)).toBe(0);
  });

  it("useClock ticks while running and stops after", async () => {
    const { result, rerender } = renderHook(({ on }) => useClock(on), { initialProps: { on: true } });
    const t0 = result.current;
    await advance(1_000);
    expect(result.current).toBeGreaterThanOrEqual(t0 + 1_000);
    rerender({ on: false });
    const stopped = result.current;
    await advance(1_000);
    expect(result.current).toBe(stopped);
  });
});
