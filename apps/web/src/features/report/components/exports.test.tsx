import { act, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { API_URL, TIMEOUT_MS } from "@/lib/api";
import strings from "@/i18n/strings/report";
import { mockFetch } from "@/test/fixtures";
import { README, renderWith } from "./__fixtures__/report";
import ExportButtons from "./ExportButtons";
import ReadmePreview from "./ReadmePreview";
import { README_PATH, copyText, fetchReadme, selectContents, useReadme } from "./readme";

const S = strings.en;
const text = () => new Response(README, { status: 200, headers: { "Content-Type": "text/markdown" } });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("ExportButtons", () => {
  it("links both CSVs to the API origin as plain downloads", () => {
    renderWith(<ExportButtons onCopy={vi.fn()} canCopy />);
    const forecasts = screen.getByRole("link", { name: "Download forecasts.csv" });
    expect(forecasts).toHaveAttribute("href", `${API_URL}/api/export/forecasts.csv`);
    expect(forecasts).toHaveAttribute("download", "forecasts.csv");
    expect(screen.getByRole("link", { name: "Download portfolio.csv" })).toHaveAttribute(
      "href",
      `${API_URL}/api/export/portfolio.csv`,
    );
  });

  it("copies the README block on click, and waits until it has loaded", async () => {
    const onCopy = vi.fn();
    const { unmount } = renderWith(<ExportButtons onCopy={onCopy} canCopy={false} />);
    expect(screen.getByRole("button", { name: S.copyReadme })).toBeDisabled();
    unmount();
    renderWith(<ExportButtons onCopy={onCopy} canCopy />);
    await userEvent.click(screen.getByRole("button", { name: S.copyReadme }));
    expect(onCopy).toHaveBeenCalledOnce();
  });
});

describe("ReadmePreview", () => {
  it("prints the block as plain text lines, each cut with an ellipsis", async () => {
    const onCopy = vi.fn();
    renderWith(<ReadmePreview readme={{ status: "ready", text: README }} onCopy={onCopy} onRetry={vi.fn()} />);
    const box = screen.getByTestId("readme-box");
    const lines = box.querySelectorAll("p");
    expect(lines).toHaveLength(6); // blank lines dropped
    expect([...lines].every((p) => p.classList.contains("truncate"))).toBe(true);
    expect(lines[0]).toHaveClass("text-hl");
    expect(box.innerHTML).not.toContain("<h2"); // markdown is never rendered as HTML
    await userEvent.click(screen.getByRole("button", { name: S.copy }));
    expect(onCopy).toHaveBeenCalled();
  });

  it("says when it is loading and disables Copy", () => {
    renderWith(<ReadmePreview readme={{ status: "loading", text: null }} onCopy={vi.fn()} onRetry={vi.fn()} />);
    expect(screen.getByText(S.readmeLoading)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: S.copy })).toBeDisabled();
  });

  it("offers Try again when the block could not be made", async () => {
    const onRetry = vi.fn();
    renderWith(<ReadmePreview readme={{ status: "error", text: null }} onCopy={vi.fn()} onRetry={onRetry} />);
    await userEvent.click(screen.getByRole("button", { name: S.tryAgain }));
    expect(onRetry).toHaveBeenCalled();
  });
});

describe("readme helpers", () => {
  it("fetches the block as text from the API", async () => {
    const fetch = mockFetch({ [README_PATH]: text });
    await expect(fetchReadme(new AbortController().signal)).resolves.toBe(README);
    expect(fetch.mock.calls[0][0]).toBe(`${API_URL}${README_PATH}`);
  });

  it("throws on a non-2xx answer", async () => {
    mockFetch({});
    await expect(fetchReadme(new AbortController().signal)).rejects.toThrow("readme 404");
  });

  it("gives up after the timeout and follows the caller's abort", async () => {
    vi.useFakeTimers();
    let seen: AbortSignal | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            seen = init.signal ?? undefined;
            init.signal?.addEventListener("abort", () => {
              reject(new DOMException("aborted", "AbortError"));
            });
          }),
      ),
    );
    const pending = fetchReadme(new AbortController().signal);
    vi.advanceTimersByTime(TIMEOUT_MS);
    await expect(pending).rejects.toThrow();
    expect(seen?.aborted).toBe(true);

    const outer = new AbortController();
    const second = fetchReadme(outer.signal);
    outer.abort();
    await expect(second).rejects.toThrow();
  });

  it("useReadme loads, fails and retries", async () => {
    let ok = false;
    mockFetch({ [README_PATH]: () => (ok ? text() : new Response("", { status: 500 })) });
    const { result } = renderHook(() => useReadme());
    expect(result.current.status).toBe("loading");
    await waitFor(() => {
      expect(result.current.status).toBe("error");
    });
    ok = true;
    act(() => {
      result.current.retry();
    });
    await waitFor(() => {
      expect(result.current.text).toBe(README);
    });
  });

  it("useReadme ignores an answer after unmount", () => {
    mockFetch({ [README_PATH]: text });
    const { unmount } = renderHook(() => useReadme());
    unmount();
  });

  it("copyText reports whether the clipboard took the text", async () => {
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("blocked"));
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    await expect(copyText("x")).resolves.toBe(true);
    await expect(copyText("x")).resolves.toBe(false);
    expect(writeText).toHaveBeenCalledWith("x");
  });

  it("selectContents selects the whole box, and does nothing without one", () => {
    const el = document.createElement("div");
    el.textContent = README;
    document.body.append(el);
    selectContents(el);
    expect(window.getSelection()?.toString()).toBe(README);
    selectContents(null);
    el.remove();
  });
});
