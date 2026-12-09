/** Thin fetch wrapper for the FastAPI service. Errors always arrive as `ApiError` with a contract `code`. */
import type { ApiErrorBody } from "@/types";

const DEFAULT_API_URL = "http://localhost:8000";

export const API_URL = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL).replace(/\/$/, "");

/** Code used when the server could not be reached at all (status 0). */
export const NETWORK_ERROR_CODE = "network";

/** Error with the contract's `code` (spec 20 maps codes to states). Network failures get code "network". */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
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

/** GET `path` from the API and parse JSON. Throws `ApiError` on network failure or a non-2xx status. */
export async function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(0, NETWORK_ERROR_CODE, "Can't reach the server.");
  }
  if (!res.ok) {
    const body = await readErrorBody(res);
    throw new ApiError(res.status, body.code ?? `http_${res.status}`, body.detail ?? res.statusText);
  }
  return (await res.json()) as T;
}
