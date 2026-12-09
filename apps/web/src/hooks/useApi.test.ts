import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_PREFIX, writeCache } from "@/lib/api";
import { jsonResponse } from "@/test/fixtures";
import { BACKOFF_STEADY_MS, GIVE_UP_MS, nextDelay, useApi } from "./useApi";

const down = () => Promise.reject(new TypeError("Failed to fetch"));
const ok = (body: unknown) => () => Promise.resolve(jsonResponse(body));

/** Stub fetch with one answer per call; calls past the list repeat the last answer. */
function fetchSequence(...answers: (() => Promise<Response>)[]) {
  let i = 0;
  const fn = vi.fn(() => {
    const answer = answers.at(Math.min(i, answers.length - 1)) ?? down;
    i += 1;
    return answer();
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

/** Let pending promises settle, then advance fake time by `ms`. */
async function advance(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  sessionStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("nextDelay", () => {
  it("backs off 1, 2, 4, 8 s, then every 15 s, and gives up after 5 minutes", () => {
    expect([0, 1, 2, 3, 4, 9].map((n) => nextDelay(n, 0))).toEqual([1000, 2000, 4000, 8000, 15000, 15000]);
    expect(nextDelay(20, GIVE_UP_MS)).toBeNull();
    expect(nextDelay(20, GIVE_UP_MS * 10, Infinity)).toBe(BACKOFF_STEADY_MS);
  });
});

describe("useApi", () => {
  it("stays idle without a path and fetches nothing", () => {
    const fetchFn = fetchSequence(ok({}));
    const { result } = renderHook(() => useApi(null));
    expect(result.current.status).toBe("idle");
    expect(result.current.data).toBeNull();
    expect(fetchFn).not.toHaveBeenCalled();
  });

  it("goes loading → ready and caches the answer", async () => {
    fetchSequence(ok({ n: 1 }));
    const { result } = renderHook(() => useApi<{ n: number }>("/api/x"));
    expect(result.current.status).toBe("loading");
    await advance();
    expect(result.current.status).toBe("ready");
    expect(result.current.data).toEqual({ n: 1 });
    expect(result.current.fromCache).toBe(false);
    expect(result.current.asOf).not.toBeNull();
    expect(sessionStorage.getItem(`${CACHE_PREFIX}/api/x`)).toContain('"n":1');
  });

  it("retries network failures after 1, 2, 4, 8 and 15 s, then recovers", async () => {
    const fetchFn = fetchSequence(down, down, down, down, down, ok({ n: 2 }));
    const { result } = renderHook(() => useApi<{ n: number }>("/api/x"));
    await advance();
    expect(fetchFn).toHaveBeenCalledTimes(1);
    expect(result.current.status).toBe("error");
    expect(result.current.error?.code).toBe("network");
    expect(result.current.failures).toBe(1);
    expect(result.current.retryAt).toBe(Date.now() + 1000);

    for (const [ms, calls] of [
      [1000, 2],
      [2000, 3],
      [4000, 4],
      [8000, 5],
    ] as const) {
      await advance(ms - 1);
      expect(fetchFn).toHaveBeenCalledTimes(calls - 1);
      await advance(1);
      expect(fetchFn).toHaveBeenCalledTimes(calls);
    }
    expect(result.current.failures).toBe(5);
    await advance(BACKOFF_STEADY_MS);
    expect(fetchFn).toHaveBeenCalledTimes(6);
    expect(result.current.status).toBe("ready");
    expect(result.current.data).toEqual({ n: 2 });
    expect(result.current.failures).toBe(0);
    expect(result.current.retryAt).toBeNull();
  });

  it("stops retrying after 5 minutes and starts again on refetch", async () => {
    const fetchFn = fetchSequence(down);
    const { result } = renderHook(() => useApi("/api/x"));
    await advance(GIVE_UP_MS + 60_000);
    const calls = fetchFn.mock.calls.length;
    expect(result.current.retryAt).toBeNull();
    await advance(60_000);
    expect(fetchFn).toHaveBeenCalledTimes(calls);

    act(() => {
      result.current.refetch();
    });
    await advance();
    expect(fetchFn).toHaveBeenCalledTimes(calls + 1);
    expect(result.current.retryAt).not.toBeNull();
  });

  it("does not retry a 4xx and exposes its contract code", async () => {
    const fetchFn = fetchSequence(() =>
      Promise.resolve(jsonResponse({ detail: "No research yet.", code: "no_run_yet" }, 404)),
    );
    const { result } = renderHook(() => useApi("/api/runs/latest"));
    await advance(60_000);
    expect(fetchFn).toHaveBeenCalledTimes(1);
    expect(result.current.status).toBe("error");
    expect(result.current.error?.code).toBe("no_run_yet");
    expect(result.current.data).toBeNull();
    expect(result.current.fromCache).toBe(false);
    expect(result.current.retryAt).toBeNull();
  });

  it("falls back to the sessionStorage copy with its 'as of' time when the first fetch fails", async () => {
    writeCache("/api/x", { n: 7 }, new Date("2026-12-09T10:00:00Z"));
    fetchSequence(down);
    const { result } = renderHook(() => useApi<{ n: number }>("/api/x"));
    await advance();
    expect(result.current.status).toBe("error");
    expect(result.current.data).toEqual({ n: 7 });
    expect(result.current.fromCache).toBe(true);
    expect(result.current.asOf).toBe("2026-12-09T10:00:00.000Z");
  });

  it("keeps the last good data on screen when a poll fails", async () => {
    fetchSequence(ok({ n: 1 }), down);
    const { result } = renderHook(() => useApi<{ n: number }>("/api/x", { pollMs: 10_000 }));
    await advance();
    const asOf = result.current.asOf;
    await advance(10_000);
    expect(result.current.status).toBe("error");
    expect(result.current.data).toEqual({ n: 1 });
    expect(result.current.fromCache).toBe(true);
    expect(result.current.asOf).toBe(asOf);
  });

  it("keeps the old data while a refetch loads", async () => {
    fetchSequence(ok({ n: 1 }), ok({ n: 2 }));
    const { result } = renderHook(() => useApi<{ n: number }>("/api/x"));
    await advance();
    act(() => {
      result.current.refetch();
    });
    expect(result.current.status).toBe("loading");
    expect(result.current.data).toEqual({ n: 1 });
    await advance();
    expect(result.current.data).toEqual({ n: 2 });
  });

  it("starts empty when the path changes", async () => {
    fetchSequence(ok({ n: 1 }), ok({ n: 2 }));
    const { result, rerender } = renderHook(({ path }) => useApi<{ n: number }>(path), {
      initialProps: { path: "/api/a" },
    });
    await advance();
    rerender({ path: "/api/b" });
    expect(result.current.status).toBe("loading");
    expect(result.current.data).toBeNull();
    await advance();
    expect(result.current.data).toEqual({ n: 2 });
  });

  it("ignores an answer that arrives after unmount", async () => {
    let resolve: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((r) => {
            resolve = r;
          }),
      ),
    );
    const { unmount } = renderHook(() => useApi("/api/x"));
    unmount();
    resolve(jsonResponse({ n: 1 }));
    await advance();
    expect(sessionStorage.getItem(`${CACHE_PREFIX}/api/x`)).toBeNull();
  });
});
