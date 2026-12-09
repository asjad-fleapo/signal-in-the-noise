import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { Lang } from "@/types";
import { EXPLAIN_EN, EXPLAIN_HI, FORECAST_HDFC, FORECASTS, RESEARCH } from "./components/__fixtures__/explain";
import { PENDING_MAX_POLLS, PENDING_POLL_MS, useExplainData } from "./useExplainData";

const EN = "/api/explain/HDFCBANK?lang=en";
const HI = "/api/explain/HDFCBANK?lang=hi";
const RES = "/api/research/HDFCBANK";
const LIST = "/api/forecasts";
const PENDING = () => jsonResponse({ code: "explain_pending" }, 202);

const ok = {
  [EN]: () => jsonResponse(EXPLAIN_EN),
  [HI]: () => jsonResponse(EXPLAIN_HI),
  [RES]: () => jsonResponse(RESEARCH),
  [LIST]: () => jsonResponse(FORECASTS),
};

const calls = (fetch: ReturnType<typeof mockFetch>, path: string) =>
  fetch.mock.calls.filter(([url]) => (url as string).endsWith(path)).length;

function setup(lang: Lang = "en", ticker = "HDFCBANK") {
  return renderHook(({ l }) => useExplainData(ticker, l), { initialProps: { l: lang } });
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("useExplainData", () => {
  it("loads both languages, the research and the forecast list", async () => {
    const fetch = mockFetch(ok);
    const { result, rerender } = setup();
    expect(result.current.status).toBe("loading");
    await waitFor(() => {
      expect(result.current.status).toBe("ready");
    });
    expect(result.current.card).toEqual(EXPLAIN_EN);
    expect(result.current.english).toEqual(EXPLAIN_EN);
    await waitFor(() => {
      expect(result.current.research).toEqual(RESEARCH);
    });
    expect(result.current.forecasts).toHaveLength(FORECASTS.forecasts.length);
    expect(result.current.resolvesOn).toBe("2027-01-06");
    expect(calls(fetch, HI)).toBe(1); // fetched up front, so the toggle is instant
    rerender({ l: "hi" });
    expect(result.current.card).toEqual(EXPLAIN_HI);
    expect(result.current.hindiNote).toBeNull();
    expect(calls(fetch, HI)).toBe(1);
  });

  it("shows the English card with a note while Hindi is pending, polls, then swaps in Hindi", async () => {
    vi.useFakeTimers();
    let hindiReady = false;
    const fetch = mockFetch({ ...ok, [HI]: () => (hindiReady ? jsonResponse(EXPLAIN_HI) : PENDING()) });
    const { result } = setup("hi");
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(result.current.status).toBe("ready");
    expect(result.current.card).toEqual(EXPLAIN_EN);
    expect(result.current.hindiNote).toBe("pending");

    const before = calls(fetch, HI);
    await act(() => vi.advanceTimersByTimeAsync(PENDING_POLL_MS));
    expect(calls(fetch, HI)).toBeGreaterThan(before);

    hindiReady = true;
    await act(() => vi.advanceTimersByTimeAsync(PENDING_POLL_MS));
    expect(result.current.card).toEqual(EXPLAIN_HI);
    expect(result.current.hindiNote).toBeNull();
    const done = calls(fetch, HI);
    await act(() => vi.advanceTimersByTimeAsync(PENDING_POLL_MS * 3));
    expect(calls(fetch, HI)).toBe(done); // polling stopped
  });

  it("stops polling after ten pending answers and keeps the English card", async () => {
    vi.useFakeTimers();
    const fetch = mockFetch({ ...ok, [HI]: PENDING });
    const { result } = setup("hi");
    await act(() => vi.advanceTimersByTimeAsync(0));
    for (let i = 0; i < PENDING_MAX_POLLS + 2; i += 1) await act(() => vi.advanceTimersByTimeAsync(PENDING_POLL_MS));
    const settled = calls(fetch, HI);
    expect(settled).toBeLessThanOrEqual(PENDING_MAX_POLLS + 2);
    await act(() => vi.advanceTimersByTimeAsync(PENDING_POLL_MS * 5));
    expect(calls(fetch, HI)).toBe(settled);
    expect(result.current.hindiNote).toBe("pending");
  });

  it("falls back to English with a note when Hindi fails", async () => {
    mockFetch({ ...ok, [HI]: () => jsonResponse({ detail: "boom", code: "llm_failed" }, 500) });
    const { result } = setup("hi");
    await waitFor(() => {
      expect(result.current.hindiNote).toBe("failed");
    });
    expect(result.current.card).toEqual(EXPLAIN_EN);
  });

  it.each([
    [404, "unknown_ticker", "unknown"],
    [404, "not_found", "not_explained"],
    [500, "internal", "error"],
  ] as const)("maps %i %s to %s", async (status, code, expected) => {
    mockFetch({ ...ok, [EN]: () => jsonResponse({ detail: "x", code }, status) });
    const { result } = setup();
    await waitFor(() => {
      expect(result.current.status).toBe(expected);
    });
    expect(result.current.card).toBeNull();
  });

  it("refetches a card older than the forecast and shows the new version, never the old one", async () => {
    let served = 0;
    const v2 = { ...EXPLAIN_EN, version: 2, p_yes: 54 };
    const research = { ...RESEARCH, forecast: { ...FORECAST_HDFC, version: 2, p_yes: 54 } };
    const fetch = mockFetch({
      ...ok,
      [EN]: () => {
        served += 1;
        return jsonResponse(served === 1 ? EXPLAIN_EN : v2);
      },
      [RES]: () => jsonResponse(research),
    });
    const { result } = setup();
    await waitFor(() => {
      expect(result.current.card?.version).toBe(2);
    });
    expect(calls(fetch, EN)).toBe(2);
    expect(result.current.research).toEqual(research);
  });

  it("says 'not explained yet' when the refetched card is still old", async () => {
    const research = { ...RESEARCH, forecast: { ...FORECAST_HDFC, version: 2 } };
    mockFetch({ ...ok, [RES]: () => jsonResponse(research) });
    const { result } = setup();
    await waitFor(() => {
      expect(result.current.status).toBe("not_explained");
    });
    expect(result.current.card).toBeNull();
  });

  it("hides research that belongs to an older version than the card", async () => {
    mockFetch({ ...ok, [EN]: () => jsonResponse({ ...EXPLAIN_EN, version: 2 }) });
    const { result } = setup();
    await waitFor(() => {
      expect(result.current.status).toBe("ready");
    });
    await waitFor(() => {
      expect(result.current.card?.version).toBe(2);
    });
    expect(result.current.research).toBeNull();
  });

  it("retry() fetches everything again", async () => {
    const fetch = mockFetch(ok);
    const { result } = setup();
    await waitFor(() => {
      expect(result.current.status).toBe("ready");
    });
    act(() => {
      result.current.retry();
    });
    await waitFor(() => {
      expect(calls(fetch, EN)).toBe(2);
    });
    expect(calls(fetch, RES)).toBe(2);
  });

  it("serves the HDFC Bank fixture in dev with ?fixture=1, without fetching", () => {
    window.history.replaceState(null, "", "/explain/HDFCBANK?fixture=1");
    const fetch = mockFetch({});
    const { result } = setup("hi");
    expect(result.current.status).toBe("ready");
    expect(result.current.card).toEqual(EXPLAIN_HI);
    expect(result.current.research).toEqual(RESEARCH);
    expect(fetch).not.toHaveBeenCalled();
    act(() => {
      result.current.retry();
    });
    const other = setup("en", "TCS");
    expect(other.result.current.status).toBe("not_explained");
    expect(other.result.current.card).toBeNull();
  });
});
