/**
 * The README outputs block (api-contract §11): `GET /api/export/readme` answers `text/markdown`, which the JSON
 * client cannot parse, so this module reads it as plain text. It never renders the markdown as HTML: the
 * preview prints it as text and the copy buttons put the same plain text on the clipboard.
 */
import { useCallback, useEffect, useState } from "react";
import { API_URL, TIMEOUT_MS } from "@/lib/api";

export const README_PATH = "/api/export/readme";

/** Download links for the two CSVs, on the API origin only. */
export const EXPORTS = [
  { file: "forecasts.csv", href: `${API_URL}/api/export/forecasts.csv` },
  { file: "portfolio.csv", href: `${API_URL}/api/export/portfolio.csv` },
] as const;

export type ReadmeState =
  { status: "loading"; text: null } | { status: "ready"; text: string } | { status: "error"; text: null };

/** Fetch the README block as text; throws on a network failure, a 15 s timeout or a non-2xx answer. */
export async function fetchReadme(signal: AbortSignal): Promise<string> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => {
    ctrl.abort();
  }, TIMEOUT_MS);
  const forward = () => {
    ctrl.abort();
  };
  signal.addEventListener("abort", forward);
  try {
    const res = await fetch(`${API_URL}${README_PATH}`, { signal: ctrl.signal, headers: { Accept: "text/markdown" } });
    if (!res.ok) throw new Error(`readme ${String(res.status)}`);
    return await res.text();
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", forward);
  }
}

/** Load the README block once on mount; `retry()` loads it again. */
export function useReadme(): ReadmeState & { retry: () => void } {
  const [state, setState] = useState<ReadmeState>({ status: "loading", text: null });
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchReadme(ctrl.signal).then(
      (text) => {
        setState({ status: "ready", text });
      },
      () => {
        if (!ctrl.signal.aborted) setState({ status: "error", text: null });
      },
    );
    return () => {
      ctrl.abort();
    };
  }, [nonce]);

  const retry = useCallback(() => {
    setState({ status: "loading", text: null });
    setNonce((n) => n + 1);
  }, []);

  return { ...state, retry };
}

/** Put `text` on the clipboard as plain text. Resolves false when the browser blocks it. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** Select everything inside `el`, so the user can press Ctrl+C / ⌘C when the clipboard is blocked. */
export function selectContents(el: HTMLElement | null): void {
  const sel = window.getSelection();
  if (!el || !sel) return;
  sel.removeAllRanges();
  sel.selectAllChildren(el);
}
