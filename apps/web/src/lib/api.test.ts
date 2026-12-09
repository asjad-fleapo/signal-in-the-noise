import { describe, expect, it, vi } from "vitest";
import {
  ABORTED_CODE,
  API_URL,
  ApiError,
  CACHE_PREFIX,
  FILE_TOO_LARGE_CODE,
  MAX_UPLOAD_BYTES,
  NETWORK_ERROR_CODE,
  TIMEOUT_MS,
  apiGet,
  apiPost,
  apiPostForm,
  isRetryable,
  readCache,
  toApiError,
  writeCache,
} from "./api";
import { jsonResponse } from "@/test/fixtures";

function stubFetch(impl: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  const fn = vi.fn(impl);
  vi.stubGlobal("fetch", fn);
  return fn;
}

async function caught(p: Promise<unknown>): Promise<ApiError> {
  try {
    await p;
  } catch (e) {
    if (e instanceof ApiError) return e;
    throw e;
  }
  throw new Error("expected apiGet to throw");
}

describe("apiGet", () => {
  it("joins the base URL and returns parsed JSON", async () => {
    const fetchFn = stubFetch(() => Promise.resolve(jsonResponse({ ok: true })));
    await expect(apiGet<{ ok: boolean }>("/health")).resolves.toEqual({ ok: true });
    expect(fetchFn.mock.calls[0]?.[0]).toBe(`${API_URL}/health`);
    expect(fetchFn.mock.calls[0]?.[1]?.signal).toBeInstanceOf(AbortSignal);
    expect(API_URL.endsWith("/")).toBe(false);
  });

  it("maps a network failure to code 'network' with status 0", async () => {
    stubFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    const err = await caught(apiGet("/api/market"));
    expect(err.status).toBe(0);
    expect(err.code).toBe(NETWORK_ERROR_CODE);
    expect(err.message).toBe("Can't reach the server.");
  });

  it("keeps the contract code and detail from an error body", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse({ detail: "Prices are not available right now.", code: "price_fetch_failed" }, 502)),
    );
    const err = await caught(apiGet("/api/market"));
    expect(err).toBeInstanceOf(Error);
    expect(err.name).toBe("ApiError");
    expect(err.status).toBe(502);
    expect(err.code).toBe("price_fetch_failed");
    expect(err.message).toBe("Prices are not available right now.");
  });

  it("falls back to http_<status> and statusText for a non-JSON error", async () => {
    stubFetch(() => Promise.resolve(new Response("<html>oops</html>", { status: 500, statusText: "Server Error" })));
    const err = await caught(apiGet("/api/market"));
    expect(err.code).toBe("http_500");
    expect(err.message).toBe("Server Error");
  });
});

/** A fetch that never answers and rejects like the browser once its signal aborts. */
function hangUntilAborted(_input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  return new Promise<Response>((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => {
      reject(new DOMException("aborted", "AbortError"));
    });
  });
}

describe("request timeout and cancel", () => {
  it("turns a 15 s hang into ApiError('network')", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn(hangUntilAborted));
    const pending = caught(apiGet("/api/market"));
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);
    const err = await pending;
    expect(err.code).toBe(NETWORK_ERROR_CODE);
    expect(err.detail).toBe("The server took too long to answer.");
    vi.useRealTimers();
  });

  it("reports a caller abort as 'aborted', not as the network", async () => {
    vi.stubGlobal("fetch", vi.fn(hangUntilAborted));
    const ctrl = new AbortController();
    const pending = caught(apiGet("/api/market", { signal: ctrl.signal }));
    ctrl.abort();
    expect((await pending).code).toBe(ABORTED_CODE);
  });

  it("returns undefined for 204 No Content", async () => {
    stubFetch(() => Promise.resolve(new Response(null, { status: 204 })));
    await expect(apiGet("/api/x")).resolves.toBeUndefined();
  });
});

describe("apiPost", () => {
  it("sends a JSON body with the JSON content type", async () => {
    const fetchFn = stubFetch(() => Promise.resolve(jsonResponse({ run_id: 8 }, 202)));
    await expect(apiPost<{ run_id: number }>("/api/runs", { tickers: ["ITC"] })).resolves.toEqual({ run_id: 8 });
    const init = fetchFn.mock.calls[0]?.[1] ?? {};
    expect(fetchFn.mock.calls[0]?.[0]).toBe(`${API_URL}/api/runs`);
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"tickers":["ITC"]}');
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("sends no body when there is none and keeps caller headers", async () => {
    const fetchFn = stubFetch(() => Promise.resolve(jsonResponse({ ok: true })));
    await apiPost("/api/runs", undefined, { headers: { "X-Demo": "1" } });
    const init = fetchFn.mock.calls[0]?.[1] ?? {};
    expect(init.body).toBeUndefined();
    expect(new Headers(init.headers).get("X-Demo")).toBe("1");
  });

  it("turns a {detail, code} answer into ApiError(code, detail)", async () => {
    stubFetch(() => Promise.resolve(jsonResponse({ detail: "A run is already going.", code: "run_in_progress" }, 409)));
    const err = await caught(apiPost("/api/runs", {}));
    expect(err.status).toBe(409);
    expect(err.code).toBe("run_in_progress");
    expect(err.detail).toBe("A run is already going.");
  });
});

describe("apiPostForm", () => {
  it("sends multipart form data without forcing a content type", async () => {
    const fetchFn = stubFetch(() => Promise.resolve(jsonResponse({ shock_id: "shk_1" }, 202)));
    const form = new FormData();
    form.append("text", "RBI hikes repo rate");
    form.append("file", new File(["%PDF-1.7"], "note.pdf", { type: "application/pdf" }));
    await expect(apiPostForm("/api/shock", form)).resolves.toEqual({ shock_id: "shk_1" });
    const init = fetchFn.mock.calls[0]?.[1] ?? {};
    expect(init.method).toBe("POST");
    expect(init.body).toBe(form);
    expect(init.headers).toBeUndefined();
  });

  it("refuses a file over 5 MB before sending anything", async () => {
    const fetchFn = stubFetch(() => Promise.resolve(jsonResponse({})));
    const form = new FormData();
    form.append("file", new File([new Uint8Array(MAX_UPLOAD_BYTES + 1)], "big.pdf"));
    const err = await caught(apiPostForm("/api/shock", form));
    expect(err.status).toBe(413);
    expect(err.code).toBe(FILE_TOO_LARGE_CODE);
    expect(fetchFn).not.toHaveBeenCalled();
  });
});

describe("last-good cache", () => {
  it("round-trips data with its fetch time", () => {
    writeCache("/api/market", { a: 1 }, new Date("2026-12-09T10:00:00Z"));
    expect(sessionStorage.getItem(`${CACHE_PREFIX}/api/market`)).not.toBeNull();
    expect(readCache("/api/market")).toEqual({ data: { a: 1 }, at: "2026-12-09T10:00:00.000Z" });
    sessionStorage.clear();
  });

  it("returns null for a missing, corrupt or wrong-shaped entry", () => {
    expect(readCache("/nothing")).toBeNull();
    sessionStorage.setItem(`${CACHE_PREFIX}/bad`, "{not json");
    expect(readCache("/bad")).toBeNull();
    sessionStorage.setItem(`${CACHE_PREFIX}/shape`, JSON.stringify({ data: 1 }));
    expect(readCache("/shape")).toBeNull();
    sessionStorage.clear();
  });

  it("ignores storage that is full or blocked", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceeded");
    });
    expect(() => {
      writeCache("/api/market", { a: 1 });
    }).not.toThrow();
  });
});

describe("error helpers", () => {
  it("wraps anything thrown into an ApiError", () => {
    const same = new ApiError(500, "x", "y");
    expect(toApiError(same)).toBe(same);
    expect(toApiError(new Error("boom")).message).toBe("boom");
    expect(toApiError("plain").code).toBe("client_error");
  });

  it("retries only network failures and 5xx", () => {
    expect(isRetryable(new ApiError(0, NETWORK_ERROR_CODE, ""))).toBe(true);
    expect(isRetryable(new ApiError(503, "llm_unavailable", ""))).toBe(true);
    expect(isRetryable(new ApiError(404, "no_run_yet", ""))).toBe(false);
    expect(isRetryable(new ApiError(0, ABORTED_CODE, ""))).toBe(false);
  });
});
