import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import strings from "@/i18n/strings/research";
import { CACHE_PREFIX } from "@/lib/api";
import { jsonResponse } from "@/test/fixtures";
import type { Research } from "@/types";
import { calls, DOC, PAGE_TEST, ready, renderResearch, ROUTES, urlOf, where } from "./components/__fixtures__/harness";
import { FORECAST, RESEARCH, sectionOf } from "./components/__fixtures__/research";
import { POLL_MS } from "./Research";

const EN = strings.en;

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

const withDoc = (doc: Partial<Research>) => ({ ...ROUTES, [DOC]: () => jsonResponse({ ...RESEARCH, ...doc }) });

describe("Research: team tab", PAGE_TEST, () => {
  it("opens on the team tab with the header, findings, chat and the Judge", async () => {
    renderResearch();
    await ready();
    expect(screen.getByRole("tab", { name: EN.tabTeam })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("NSE: HDFCBANK · Banking")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: EN.findingsTitle })).toBeInTheDocument();
    const chat = screen.getByRole("list", { name: EN.chatAria });
    expect(within(chat).getAllByRole("listitem")).toHaveLength(4);
    expect(within(chat).getByText(EN.judgeReady)).toBeInTheDocument();
    expect(screen.getByText("Read today: 3 result pages")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: EN.seeVerdict })).toBeEnabled();
  });

  it("gives checked and reworded findings chips, opinion and cut none, and strikes the cut claim", async () => {
    renderResearch();
    await ready();
    const items = within(sectionOf(screen.getByRole("heading", { name: EN.findingsTitle }))).getAllByRole("listitem");
    const chips = (li: HTMLElement) => within(li).queryAllByRole("button", { name: /^Receipt S/ });
    expect(chips(items[0])).toHaveLength(1);
    expect(chips(items[1])).toHaveLength(1);
    expect(chips(items[2])).toHaveLength(0);
    expect(chips(items[3])).toHaveLength(0);
    expect(within(items[1]).getByText(/Was "HDFC deposits are catching up"/)).toBeInTheDocument();
    expect(within(items[2]).getByText(EN.opinionNote)).toBeInTheDocument();
    const del = items[3].querySelector("del");
    expect(del).toHaveTextContent("HDFC is gaining home-loan share");
    expect(within(items[3]).getByText("Cut, no source")).toBeInTheDocument();
    expect(within(items[3]).getByText(EN.cutNote)).toBeInTheDocument();
  });

  it("shows the support counts from the API", async () => {
    renderResearch();
    await ready();
    expect(screen.getByText("9 claims")).toBeInTheDocument();
    expect(screen.getByText("5 checked")).toBeInTheDocument();
    expect(screen.getByText("2 cut")).toBeInTheDocument();
  });

  it("links the Skeptic's ignored posts to News check for this ticker", async () => {
    renderResearch();
    await ready();
    expect(screen.getByRole("link", { name: /2 posts ignored/ })).toHaveAttribute(
      "href",
      "/news?ticker=HDFCBANK&trust=rejected",
    );
  });

  it("says 1 post ignored in the singular", async () => {
    const turns = RESEARCH.turns.map((t) => (t.excluded ? { ...t, excluded: t.excluded.slice(0, 1) } : t));
    renderResearch(undefined, withDoc({ turns }));
    await ready();
    expect(screen.getByRole("link", { name: /1 post ignored/ })).toBeInTheDocument();
  });

  it("shows the empty-findings line", async () => {
    renderResearch(undefined, withDoc({ findings: [], receipts: [] }));
    await ready();
    expect(screen.getByText(EN.noFindings)).toBeInTheDocument();
  });
});

describe("Research: tabs and URL", PAGE_TEST, () => {
  it("switches tabs through ?tab without a new request, and Back returns to the chat", async () => {
    const user = userEvent.setup();
    const { fetch } = renderResearch();
    await ready();
    await user.click(screen.getByRole("button", { name: EN.seeVerdict }));
    await where("/research/HDFCBANK?tab=verdict");
    expect(screen.getByRole("tab", { name: EN.tabVerdict })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", "research-tab-verdict");
    await user.click(screen.getByRole("button", { name: "history back" }));
    await where(/^\/research\/HDFCBANK$/);
    expect(screen.getByRole("heading", { name: EN.chatTitle })).toBeInTheDocument();
    expect(calls(fetch, DOC)).toBe(1);
  });

  it("moves between tabs with the arrow keys", async () => {
    const user = userEvent.setup();
    renderResearch();
    await ready();
    screen.getByRole("tab", { name: EN.tabTeam }).focus();
    await user.keyboard("{ArrowRight}");
    await where("tab=verdict");
    expect(screen.getByRole("tab", { name: EN.tabVerdict })).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    await where("tab=team");
    await user.keyboard("{End}");
    await where("tab=verdict");
    await user.keyboard("{Home}");
    await where("tab=team");
    await user.keyboard("{ArrowLeft}");
    await where("tab=verdict");
    await user.keyboard("a");
    expect(screen.getByTestId("where")).toHaveTextContent("tab=verdict");
  });

  it("drops the receipt when the tab changes", async () => {
    const user = userEvent.setup();
    renderResearch("/research/HDFCBANK?tab=verdict&receipt=S1");
    await screen.findByRole("dialog", undefined, { timeout: 10_000 });
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("tab", { name: EN.tabTeam }));
    await where(/^\/research\/HDFCBANK\?tab=team$/);
  });
});

describe("Research: states", PAGE_TEST, () => {
  it("shows the 40-stocks state for an unknown ticker", async () => {
    const user = userEvent.setup();
    renderResearch("/research/XYZ", {
      ...ROUTES,
      "/api/research/XYZ": () => jsonResponse({ detail: "unknown", code: "unknown_ticker" }, 404),
    });
    expect(await screen.findByText(EN.unknownTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: EN.backToAll }));
    await where(/^\/$/);
  });

  it("does not even ask the API about a malformed ticker", async () => {
    const { fetch } = renderResearch("/research/%3Cscript%3E");
    expect(await screen.findByText(EN.unknownTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    expect(fetch.mock.calls.some(([u]) => urlOf(u).includes("/api/research/"))).toBe(false);
  });

  it("explains that no run has finished yet", async () => {
    renderResearch(undefined, { ...ROUTES, [DOC]: () => jsonResponse({ detail: "none", code: "no_run_yet" }, 404) });
    expect(await screen.findByText(EN.noRunTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
  });

  it("offers Try again when the research cannot load", async () => {
    const user = userEvent.setup();
    let fail = true;
    renderResearch(undefined, {
      ...ROUTES,
      [DOC]: () => (fail ? jsonResponse({ detail: "bad", code: "bad_request" }, 400) : jsonResponse(RESEARCH)),
    });
    expect(await screen.findByText(EN.loadFailedTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    fail = false;
    await user.click(screen.getByRole("button", { name: EN.tryAgain }));
    await ready();
  });

  it("marks stale research and refreshes it", async () => {
    const user = userEvent.setup();
    const { fetch } = renderResearch(undefined, withDoc({ status: "stale" }));
    await ready();
    expect(screen.getByText(/From run #4\. A newer run is available\./)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: EN.refresh }));
    await waitFor(() => {
      expect(calls(fetch, DOC)).toBe(2);
    });
  });

  it("shows a failed run above the last good research", async () => {
    renderResearch(undefined, withDoc({ status: "failed" }));
    await ready();
    expect(screen.getByText("The team could not finish HDFC Bank.")).toBeInTheDocument();
    expect(screen.getByText("Run #4 did not finish")).toBeInTheDocument();
  });

  it("polls every 3 s while running, with the next agent typing and the button disabled", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout"] });
    let n = 0;
    const running = { ...RESEARCH, status: "running", verdict: null, findings: [], turns: RESEARCH.turns.slice(0, 1) };
    const { fetch } = renderResearch(undefined, {
      ...ROUTES,
      [DOC]: () => jsonResponse((n += 1) === 1 ? running : RESEARCH),
    });
    await ready();
    expect(screen.getByText("Run #4 · reading")).toBeInTheDocument();
    expect(screen.getByText(EN.readNothing)).toBeInTheDocument();
    expect(screen.getByRole("list", { name: EN.chatAria })).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Bear is writing")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: EN.stillTalking })).toBeDisabled();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_MS);
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: EN.seeVerdict })).toBeEnabled();
    });
    expect(calls(fetch, DOC)).toBeGreaterThanOrEqual(2);
  });

  it("shows the waiting Judge on the verdict tab until a verdict exists", async () => {
    const user = userEvent.setup();
    renderResearch("/research/HDFCBANK?tab=verdict", withDoc({ verdict: null }));
    expect(await screen.findByText(EN.verdictWaiting, undefined, { timeout: 10_000 })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: EN.watchChat }));
    await where("tab=team");
  });

  it("reads the rank from a forecasts list another screen cached", async () => {
    const forecasts = [
      { ...FORECAST, ticker: "TCS", p_yes: 70 },
      { ...FORECAST, ticker: "HDFCBANK", p_yes: 57 },
    ];
    sessionStorage.setItem(
      `${CACHE_PREFIX}/api/forecasts`,
      JSON.stringify({ data: { forecasts }, at: "2026-12-09T10:00:00Z" }),
    );
    renderResearch();
    await ready();
    expect(screen.getByText(/#2 of 40 today/)).toBeInTheDocument();
  });
});
