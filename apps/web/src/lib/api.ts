/**
 * Thin fetch wrapper for the FastAPI service (spec 20, Logic 7-8).
 * Every failure arrives as `ApiError` with a contract `code`; a refused connection or a 15 s hang is code "network".
 * Screens never call `fetch` themselves: they go through `useApi` / `useSSE`, which use these helpers.
 */
import type { ApiErrorBody } from "@/types";

const DEFAULT_API_URL = "http://localhost:8000";

export const API_URL = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL).replace(/\/$/, "");

/** Code used when the server could not be reached at all (status 0), including a timeout. */
export const NETWORK_ERROR_CODE = "network";
/** Code used when the caller cancelled the request (for example the screen unmounted). */
export const ABORTED_CODE = "aborted";
/** Code used when an upload is refused before it is sent (same code the API uses for 413). */
export const FILE_TOO_LARGE_CODE = "file_too_large";

/** A request that has not answered after this long counts as a network failure. */
export const TIMEOUT_MS = 15_000;
/** Largest file `apiPostForm` will send (the API's own limit for Market Shock PDFs). */
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

/** Error with the contract's `code` (spec 20 maps codes to states). `message` and `detail` hold the plain sentence. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }

  /** The API's plain-language `detail`, the same text as `message`. */
  get detail(): string {
    return this.message;
  }
}

/** The `{detail, code}` body of an error response, or `{}` when it is not JSON. */
async function readErrorBody(res: Response): Promise<Partial<ApiErrorBody>> {
  try {
    return (await res.json()) as Partial<ApiErrorBody>;
  } catch {
    return {};
  }
}

/**
 * Send one request with a 15 s timeout and parse the JSON answer.
 * A caller `signal` still works: aborting it gives `ApiError(0, "aborted")`, not "network".
 */
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const ctrl = new AbortController();
  const state = { timedOut: false }; // an object, so the flag set in the timer is not narrowed away
  const timer = setTimeout(() => {
    state.timedOut = true;
    ctrl.abort();
  }, TIMEOUT_MS);
  const outer = init.signal;
  const forward = () => {
    ctrl.abort();
  };
  outer?.addEventListener("abort", forward);

  try {
    let res: Response;
    try {
      res = await fetch(`${API_URL}${path}`, { ...init, signal: ctrl.signal });
    } catch {
      if (outer?.aborted && !state.timedOut) throw new ApiError(0, ABORTED_CODE, "The request was cancelled.");
      throw new ApiError(
        0,
        NETWORK_ERROR_CODE,
        state.timedOut ? "The server took too long to answer." : "Can't reach the server.",
      );
    }
    if (!res.ok) {
      const body = await readErrorBody(res);
      throw new ApiError(res.status, body.code ?? `http_${res.status}`, body.detail ?? res.statusText);
    }
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
    outer?.removeEventListener("abort", forward);
  }
}

/** GET `path` from the API and parse JSON. Throws `ApiError` on network failure, timeout or a non-2xx status. */
export function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  return request<T>(path, init);
}

/** POST a JSON body. Never retried automatically (spec 20, Logic 7): the caller shows a toast with "Try again". */
export function apiPost<T>(path: string, body?: unknown, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  return request<T>(path, {
    ...init,
    method: "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

/**
 * POST multipart form data (file uploads). Files over 5 MB are refused here, before anything is sent.
 * The browser sets the multipart Content-Type with its boundary, so no header is added.
 */
export function apiPostForm<T>(path: string, form: FormData, init?: RequestInit): Promise<T> {
  for (const value of form.values()) {
    if (value instanceof Blob && value.size > MAX_UPLOAD_BYTES) {
      return Promise.reject(new ApiError(413, FILE_TOO_LARGE_CODE, "PDFs up to 5 MB only."));
    }
  }
  return request<T>(path, { ...init, method: "POST", body: form });
}

/** sessionStorage prefix for the last good answer of each GET path (spec 20, Logic 8). */
export const CACHE_PREFIX = "dost:cache:";

/** A cached GET answer and when it was fetched (ISO time), for the "as of" tag. */
export interface Cached<T> {
  data: T;
  at: string;
}

/** Remember the last good answer for `path`. Only public API data goes here. Storage errors are ignored. */
export function writeCache(path: string, data: unknown, at: Date = new Date()): void {
  try {
    sessionStorage.setItem(CACHE_PREFIX + path, JSON.stringify({ data, at: at.toISOString() }));
  } catch {
    /* storage full or blocked: the app just has no offline copy */
  }
}

/** The last good answer for `path`, or null when there is none or it cannot be read. */
export function readCache<T>(path: string): Cached<T> | null {
  try {
    const raw = sessionStorage.getItem(CACHE_PREFIX + path);
    if (raw === null) return null;
    const parsed = JSON.parse(raw) as Partial<Cached<T>>;
    return typeof parsed.at === "string" && "data" in parsed ? { data: parsed.data as T, at: parsed.at } : null;
  } catch {
    return null;
  }
}

/** Turn anything thrown into an `ApiError` so hooks only deal with one error type. */
export function toApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  return new ApiError(0, "client_error", e instanceof Error ? e.message : String(e));
}

/** Errors worth retrying by themselves: the network, or a 5xx from the server. */
export function isRetryable(err: ApiError): boolean {
  return err.code === NETWORK_ERROR_CODE || err.status >= 500;
}
