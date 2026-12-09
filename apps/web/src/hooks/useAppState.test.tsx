import { act, render, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MARKET_STRIP, jsonResponse } from "@/test/fixtures";
import type { MarketStrip } from "@/types";
import { forcedState, minutesSince, useAppState, useAppStateContext } from "./useAppState";

function wrapperAt(path: string) {
  return ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter>;
}

async function advance(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

let healthUp = true;

beforeEach(() => {
  healthUp = true;
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => (healthUp ? Promise.resolve(jsonResponse({ ok: true })) : Promise.reject(new TypeError("down")))),
  );
});

afterEach(() => {
  vi.useRealTimers();
});

describe("forcedState", () => {
  it("reads ?state= in dev only, and only the six known kinds", () => {
    expect(forcedState("?state=offline", true)).toBe("offline");
    expect(forcedState("?tab=team&state=empty", true)).toBe("empty");
    expect(forcedState("?state=offline", false)).toBeNull();
    expect(forcedState("?state=broken", true)).toBeNull();
    expect(forcedState("", true)).toBeNull();
  });
});

describe("minutesSince", () => {
  it("floors whole minutes and never goes below zero", () => {
    const asOf = "2026-12-09T09:00:00Z";
    expect(minutesSince(asOf, Date.parse("2026-12-09T09:47:59Z"))).toBe(47);
    expect(minutesSince(asOf, Date.parse("2026-12-09T08:00:00Z"))).toBe(0);
  });
});

describe("useAppState", () => {
  const OPEN: MarketStrip = { ...MARKET_STRIP, market_open: true };

  it("is all clear when the API answers and the market is open", async () => {
    const { result } = renderHook(() => useAppState(OPEN), { wrapper: wrapperAt("/") });
    await advance();
    expect(result.current).toMatchObject({ offline: false, stale: false, closed: false, forced: null });
    expect(result.current.staleMinutes).toBeNull();
  });

  it("reads closed and stale from the market strip", () => {
    const closed = renderHook(() => useAppState(MARKET_STRIP), { wrapper: wrapperAt("/") });
    expect(closed.result.current.closed).toBe(true);

    const asOf = new Date(Date.now() - 47 * 60_000).toISOString();
    const stale = renderHook(() => useAppState({ ...OPEN, stale: true, as_of: asOf }), { wrapper: wrapperAt("/") });
    expect(stale.result.current).toMatchObject({ stale: true, closed: false, staleMinutes: 47 });

    const none = renderHook(() => useAppState(null), { wrapper: wrapperAt("/") });
    expect(none.result.current).toMatchObject({ stale: false, closed: false });
  });

  it("goes offline after /health fails twice in a row and clears itself when it answers", async () => {
    const { result } = renderHook(() => useAppState(OPEN), { wrapper: wrapperAt("/") });
    await advance();
    healthUp = false;
    await advance(10_000); // next health poll fails once: one blip is not an outage
    expect(result.current.offline).toBe(false);
    await advance(1_000); // the 1 s retry fails too
    expect(result.current.offline).toBe(true);
    expect(result.current.retryAt).not.toBeNull();

    healthUp = true;
    await advance(15_000);
    expect(result.current.offline).toBe(false);
    expect(result.current.retryAt).toBeNull();
  });

  it("retries at once when asked", async () => {
    healthUp = false;
    const { result } = renderHook(() => useAppState(OPEN), { wrapper: wrapperAt("/") });
    await advance(1_000);
    expect(result.current.offline).toBe(true);
    healthUp = true;
    act(() => {
      result.current.retry();
    });
    await advance();
    expect(result.current.offline).toBe(false);
  });

  it.each([
    ["offline", { offline: true }],
    ["stale", { stale: true, closed: false }],
    ["closed", { closed: true, stale: false }],
    ["empty", { forced: "empty", offline: false }],
    ["loading", { forced: "loading" }],
    ["error", { forced: "error" }],
  ])("forces ?state=%s in dev", async (state, expected) => {
    const market = state === "closed" ? { ...OPEN, stale: true } : OPEN;
    const { result } = renderHook(() => useAppState(market), { wrapper: wrapperAt(`/?state=${state}`) });
    await advance();
    expect(result.current).toMatchObject(expected);
  });
});

describe("useAppStateContext", () => {
  it("throws a clear error outside the shell", () => {
    function Orphan() {
      useAppStateContext();
      return null;
    }
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => render(<Orphan />)).toThrow(/AppShell/);
  });
});
