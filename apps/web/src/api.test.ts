import { describe, expect, it, vi } from "vitest";
import { API_URL, ApiError, NETWORK_ERROR_CODE, apiGet } from "./api";
import { jsonResponse } from "./test/fixtures";

function stubFetch(impl: () => Promise<Response>) {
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
    expect(fetchFn).toHaveBeenCalledWith(`${API_URL}/health`, undefined);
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
