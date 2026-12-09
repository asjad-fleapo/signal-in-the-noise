import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MARKET_STRIP, jsonResponse, mockFetch } from "@/test/fixtures";
import { POLL_MS, useMarket } from "./useMarket";

/** Let pending fetch promises and the state updates after them settle. */
const flush = () =>
  act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });

describe("useMarket", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("is loading until the first response, then holds the strip", async () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    const { result } = renderHook(() => useMarket());
    expect(result.current).toEqual({ data: null, error: null, loading: true });
    await flush();
    expect(result.current).toEqual({ data: MARKET_STRIP, error: null, loading: false });
  });

  it("polls every minute", async () => {
    const fetchFn = mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderHook(() => useMarket());
    await flush();
    expect(fetchFn).toHaveBeenCalledTimes(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    expect(fetchFn).toHaveBeenCalledTimes(2);
  });

  it("keeps the last good strip when a later poll fails, and clears the error on recovery", async () => {
    let up = true;
    mockFetch({
      "/api/market": () =>
        up ? jsonResponse(MARKET_STRIP) : jsonResponse({ detail: "Prices are down.", code: "price_fetch_failed" }, 502),
    });
    const { result } = renderHook(() => useMarket());
    await flush();
    up = false;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    expect(result.current.data).toEqual(MARKET_STRIP);
    expect(result.current.error).toBe("Prices are down.");
    expect(result.current.loading).toBe(false);
    up = true;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    expect(result.current.error).toBeNull();
  });

  it("reports the error when the first load fails", async () => {
    mockFetch({});
    const { result } = renderHook(() => useMarket());
    await flush();
    expect(result.current).toEqual({ data: null, error: "Not Found", loading: false });
  });

  it("stops polling after unmount", async () => {
    const fetchFn = mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    const { unmount } = renderHook(() => useMarket());
    await flush();
    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS * 3);
    });
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });
});
