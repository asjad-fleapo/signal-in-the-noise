import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import en from "@/i18n/strings/home";
import { writeCache } from "@/lib/api";
import { MARKET_STRIP, RUN, jsonResponse } from "@/test/fixtures";
import type { Run } from "@/types";
import {
  FEED,
  FORECASTS,
  FakeEventSource,
  PORTFOLIO,
  RUNNING,
  feedItem,
  forecast,
  forty,
  homeRoutes,
  renderHome,
} from "./components/__fixtures__/home";
import { RUN_POLL_MS } from "./components/useRun";
import { FEED_PATH, FORECASTS_PATH, LATEST_RUN_PATH, PORTFOLIO_PATH, RUNS_PATH } from "./Home";

const S = en.en;
const fill = (s: string, vars: Record<string, string | number>) =>
  Object.entries(vars).reduce((acc, [k, v]) => acc.replaceAll(`{${k}}`, String(v)), s);

const table = () => screen.findByRole("table");
const bodyRows = (t: HTMLElement) => within(t).getAllByRole("row").slice(1); // minus the header row
const stockLinks = () => screen.getAllByRole("link", { name: /, rank \d+/ });
/** The RequestInit of every POST the page sent. */
const posts = (fetchMock: { mock: { calls: unknown[][] } }): RequestInit[] =>
  fetchMock.mock.calls.map((c) => (c[1] ?? {}) as RequestInit).filter((init) => init.method === "POST");
const calls = (fetchMock: { mock: { calls: unknown[][] } }, path: string) =>
  fetchMock.mock.calls.filter(([u]) => typeof u === "string" && u.endsWith(path)).length;
const where = () => screen.getByTestId("where").textContent;
const KEY = "owner-key-123";
/** Type the owner's run key into the open dialog and start the run. */
const startWithKey = async (key = KEY) => {
  await userEvent.type(screen.getByLabelText(S.runKey), key);
  await userEvent.click(screen.getByRole("button", { name: S.confirmStart }));
};

beforeEach(() => {
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
  sessionStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Home after a run", () => {
  it("names the page and shows the date and market state", async () => {
    renderHome();
    const h1 = screen.getByRole("heading", { level: 1 });
    expect(h1).toHaveTextContent("Today’s 40 chances");
    expect(h1).toHaveTextContent(S.greeting);
    await waitFor(() => {
      expect(h1).toHaveTextContent("Wed 9 Dec 2026 · after market close");
    });
  });

  it("shows ranks 1-5, the middle row and ranks 38-40, with the average of all 40", async () => {
    renderHome();
    const t = await table();
    const ranks = stockLinks().map((a) => Number(/rank (\d+)/.exec(a.getAttribute("aria-label") ?? "")?.[1]));
    expect(ranks).toEqual([1, 2, 3, 4, 5, 38, 39, 40]);
    expect(bodyRows(t)).toHaveLength(9);
    expect(screen.getByRole("button", { name: /\+32 more in the middle/ })).toHaveAttribute("aria-expanded", "false");
    const mean = forty().reduce((a, f) => a + f.p_yes, 0) / 40;
    expect(screen.getByText(fill(S.average, { avg: mean.toFixed(1) }))).toBeInTheDocument();
    expect(screen.getByText(fill(S.tableSub, { date: "6 Jan 2027", weeks: 4 }))).toBeInTheDocument();
    expect(within(t).getAllByRole("columnheader")).toHaveLength(6);
  });

  it("names each row link with rank, chance and range, and opens the research team tab", async () => {
    renderHome();
    await table();
    const link = screen.getByRole("link", { name: "HDFC Bank, rank 1, chance 62 out of 100, range 56 to 68" });
    expect(screen.getAllByRole("img", { name: "62 out of 100" })).toHaveLength(1);
    await userEvent.click(link);
    expect(where()).toBe("/research/HDFCBANK?tab=team");
  });

  it("marks price moves with ▲ / ▼ and a flat move without an arrow", async () => {
    renderHome();
    await table();
    await userEvent.click(screen.getByRole("button", { name: /Show all 40/ }));
    expect(screen.getAllByText("▲ 0.3%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("▼ 0.6%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("0.0%").length).toBeGreaterThan(0);
  });

  it("expands to all 40 in descending order and collapses back, keeping focus on the toggle", async () => {
    renderHome();
    const t = await table();
    await userEvent.click(screen.getByRole("button", { name: /Show all 40/ }));
    const all = stockLinks();
    expect(all).toHaveLength(40);
    const ps = all.map((a) => Number(/chance (\d+)/.exec(a.getAttribute("aria-label") ?? "")?.[1]));
    expect(ps).toEqual([...ps].sort((a, b) => b - a));
    const fewer = screen.getByRole("button", { name: S.showFewer });
    expect(fewer).toHaveAttribute("aria-expanded", "true");
    expect(fewer).toHaveFocus();
    await userEvent.click(fewer);
    expect(bodyRows(t)).toHaveLength(9);
    expect(screen.getByRole("button", { name: /Show all 40/ })).toHaveFocus();
  });

  it("shows every row and no middle row with fewer than 9 stocks", async () => {
    renderHome({
      routes: homeRoutes({ [FORECASTS_PATH]: () => jsonResponse({ run: RUN, forecasts: forty().slice(0, 6) }) }),
    });
    await table();
    expect(stockLinks()).toHaveLength(6);
    expect(screen.queryByRole("button", { name: /more in the middle/ })).toBeNull();
  });

  it("strikes through the old number of a revised forecast", async () => {
    const revised = forecast("HDFCBANK", 54, {
      name: "HDFC Bank",
      version: 2,
      reason: "RBI shock 15:42",
      prev: { p_yes: 62, band: [55, 68], version: 1, committed_at: RUN.started_at },
    });
    renderHome({
      routes: homeRoutes({ [FORECASTS_PATH]: () => jsonResponse({ run: RUN, forecasts: [revised] }) }),
    });
    await table();
    expect(screen.getByText(fill(S.was, { p: 62 }))).toBeInTheDocument();
  });

  it("links the coral button to Market Shock", async () => {
    renderHome();
    await userEvent.click(screen.getByRole("link", { name: S.checkIt }));
    expect(where()).toBe("/shock");
  });

  it("keeps the guardrail lines next to the chances and the portfolio", async () => {
    renderHome();
    await table();
    expect(screen.getByText(S.tableGuardLead)).toBeInTheDocument();
    expect(await screen.findByText(S.pfGuardLead)).toBeInTheDocument();
  });
});

describe("Market mood", () => {
  it("shows the mood, the sentence and the fear meter with words", async () => {
    renderHome();
    expect(await screen.findByText(S.moodCalm)).toBeInTheDocument();
    expect(screen.getByText(MARKET_STRIP.mood.text.en)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Fear meter at 12.40, Low" })).toBeInTheDocument();
  });

  it.each([
    ["mixed", S.moodMixed],
    ["jumpy", S.moodJumpy],
  ] as const)("names a %s market", async (key, label) => {
    renderHome({
      routes: homeRoutes({
        "/api/market": () => jsonResponse({ ...MARKET_STRIP, mood: { ...MARKET_STRIP.mood, key } }),
      }),
    });
    expect(await screen.findByText(label)).toBeInTheDocument();
  });

  it("says when the market is open and hides the meter without a VIX", async () => {
    renderHome({
      routes: homeRoutes({
        "/api/market": () => jsonResponse({ ...MARKET_STRIP, market_open: true, delayed_minutes: 15, indices: [] }),
      }),
    });
    expect(await screen.findByText(/market open · prices delayed 15 min/, { selector: "span" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Fear meter/ })).toBeNull();
  });

  it("adds the amber note when prices are stale", async () => {
    renderHome({ app: { stale: true } });
    expect(await screen.findByText(fill(S.staleNote, { time: "15:30 IST" }))).toBeInTheDocument();
  });

  it("says so when the market strip fails", async () => {
    renderHome({ routes: homeRoutes({ "/api/market": () => jsonResponse({ detail: "x", code: "x" }, 400) }) });
    expect(await screen.findByText(S.moodError)).toBeInTheDocument();
  });
});

describe("Fakes caught today", () => {
  it("counts from the feed, with a badge, the reason and the unchanged number per item", async () => {
    renderHome();
    const card = await screen.findByRole("region", { name: fill(S.fakesTitle, { n: 2 }) });
    expect(within(card).getByText("Fake or hype")).toBeInTheDocument();
    expect(within(card).getByText("Trick hidden in document")).toBeInTheDocument();
    expect(within(card).getByText(fill(S.stays, { name: "HDFCBANK", p: 62 }))).toBeInTheDocument();
    expect(within(card).getByText(fill(S.stays, { name: "T05", p: 58 }))).toBeInTheDocument();
    expect(within(card).getByText("TCS_analyst_note.pdf")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: S.seeHow })).toHaveAttribute(
      "href",
      "/news?trust=rejected,injection",
    );
    await userEvent.click(within(card).getByRole("link", { name: /TCS_analyst_note\.pdf/ }));
    expect(where()).toBe("/news#fd_0142");
  });

  it("says one fake in the singular", async () => {
    renderHome({
      routes: homeRoutes({ [FEED_PATH]: () => jsonResponse({ ...FEED, items: [feedItem("a")], caught_today: 1 }) }),
    });
    expect(await screen.findByRole("heading", { name: S.fakesTitleOne })).toBeInTheDocument();
  });

  it("turns neutral with no fakes today", async () => {
    renderHome({ routes: homeRoutes({ [FEED_PATH]: () => jsonResponse({ ...FEED, items: [], caught_today: 0 }) }) });
    expect(await screen.findByRole("heading", { name: S.fakesNone })).toBeInTheDocument();
    expect(screen.getByText(fill(S.fakesChecked, { n: 14 }))).toBeInTheDocument();
  });

  it("shows a one-line error with Try again when the feed fails", async () => {
    let fail = true;
    renderHome({
      routes: homeRoutes({
        [FEED_PATH]: () => (fail ? jsonResponse({ detail: "no", code: "bad" }, 400) : jsonResponse(FEED)),
      }),
    });
    await screen.findByText(S.fakesError);
    fail = false;
    const card = screen.getByRole("region", { name: "News check" });
    await userEvent.click(within(card).getByRole("button", { name: S.tryAgain }));
    expect(await screen.findByRole("heading", { name: fill(S.fakesTitle, { n: 2 }) })).toBeInTheDocument();
  });
});

describe("Practice portfolio", () => {
  it("matches /api/portfolio in Indian grouping, with three meters in words", async () => {
    renderHome();
    const card = await screen.findByRole("region", { name: S.pfTitle });
    expect(await within(card).findByText("₹10,01,240")).toBeInTheDocument();
    expect(within(card).getByText("▲ 0.12%")).toBeInTheDocument();
    expect(within(card).getByText("from ₹10,00,000")).toBeInTheDocument();
    expect(within(card).getByText("day 1")).toBeInTheDocument();
    expect(within(card).getByText("· Reliance")).toBeInTheDocument();
    expect(within(card).getByText("· Banking")).toBeInTheDocument();
    expect(within(card).getByText(S.limitDrawdown)).toBeInTheDocument();
    expect(within(card).getAllByText("Close to limit")).toHaveLength(2);
    expect(within(card).getByText("OK")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: S.pfOpen })).toHaveAttribute("href", "/portfolio");
  });

  it("marks a fall with ▼", async () => {
    renderHome({ routes: homeRoutes({ [PORTFOLIO_PATH]: () => jsonResponse({ ...PORTFOLIO, change_pct: -0.4 }) }) });
    expect(await screen.findByText("▼ 0.40%")).toBeInTheDocument();
  });

  it("shows a one-line error when the portfolio fails", async () => {
    renderHome({ routes: homeRoutes({ [PORTFOLIO_PATH]: () => jsonResponse({ detail: "x", code: "x" }, 400) }) });
    expect(await screen.findByText(S.pfError)).toBeInTheDocument();
  });
});

describe("Last run and Run again", () => {
  it("summarises the last run with its cost and time, without Run again outside admin mode", async () => {
    renderHome();
    expect(await screen.findByRole("heading", { name: "Run #7 done · 09:36 IST" })).toBeInTheDocument();
    expect(screen.getByText("40 of 40 stocks · 210 AI calls · ₹186 · 6 min 40 s")).toBeInTheDocument();
    expect(screen.getByText(/Answers are checked on 6 Jan 2027/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: S.behind })).toHaveAttribute("href", "/behind");
    expect(screen.queryByRole("button", { name: S.runAgain })).toBeNull();
  });

  it("falls back to the forecasts' run while /api/runs/latest is missing", async () => {
    renderHome({ routes: homeRoutes({ [LATEST_RUN_PATH]: () => jsonResponse({ detail: "x", code: "x" }, 404) }) });
    expect(await screen.findByRole("heading", { name: "Run #7 done · 09:36 IST" })).toBeInTheDocument();
  });

  it("asks for confirmation with the cost and sends nothing on Cancel", async () => {
    const { fetchMock } = renderHome({ path: "/?admin=1" });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    const dialog = screen.getByRole("dialog", { name: S.confirmTitle });
    expect(dialog).toHaveTextContent(fill(S.confirmBody, { n: 40, time: "6 min 40 s", inr: "₹186" }));
    await userEvent.click(within(dialog).getByRole("button", { name: S.cancel }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posts(fetchMock)).toHaveLength(0);
  });

  it("shows the 'already going' toast on 409 and starts nothing", async () => {
    const { fetchMock } = renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ "/api/runs": () => jsonResponse({ detail: "busy", code: "run_in_progress" }, 409) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await startWithKey();
    expect(await screen.findByText(S.toastBusy)).toBeInTheDocument();
    expect(posts(fetchMock)).toHaveLength(1);
    expect(FakeEventSource.all).toHaveLength(0);
    expect(screen.getByRole("button", { name: S.runAgain })).toBeEnabled();
    expect(calls(fetchMock, RUNS_PATH)).toBeGreaterThan(1);
  });

  it("asks for the owner's key: Start stays off until one is typed, and the key is never stored", async () => {
    const { fetchMock } = renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ "/api/runs": () => jsonResponse({ run_id: 8 }, 202) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    const dialog = screen.getByRole("dialog", { name: S.confirmTitle });
    expect(dialog).toHaveTextContent(S.confirmOwner);
    const field = within(dialog).getByLabelText(S.runKey);
    expect(field).toHaveAttribute("type", "password");
    expect(field).toHaveAccessibleDescription(S.confirmOwner);
    const start = within(dialog).getByRole("button", { name: S.confirmStart });
    expect(start).toBeDisabled();
    await userEvent.type(field, "   ");
    expect(start).toBeDisabled();
    await userEvent.clear(field);
    await userEvent.type(field, ` ${KEY} {Enter}`); // Enter submits; spaces around the key are dropped
    expect(posts(fetchMock)).toHaveLength(1);
    expect(new Headers(posts(fetchMock)[0].headers).get("X-Run-Token")).toBe(KEY);
    for (const store of [sessionStorage, localStorage]) {
      const values = Array.from({ length: store.length }, (_, i) => store.getItem(store.key(i) ?? "") ?? "");
      expect(values.join("\n")).not.toContain(KEY);
    }
  });

  it("offers the latest run instead to anyone without the key", async () => {
    const { fetchMock } = renderHome({ path: "/?admin=1" });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("link", { name: S.seeLatest }));
    expect(where()).toBe("/behind");
    expect(posts(fetchMock)).toHaveLength(0);
  });

  it.each([
    [401, "run_token_required", S.toastLocked],
    [403, "runs_locked", S.toastLocked],
    [403, "run_token_invalid", S.toastBadKey],
    [429, "run_cooldown", S.toastCooldown],
    [429, "daily_spend_cap", S.toastCap],
  ])("a %i %s says why and starts nothing", async (status, code, message) => {
    renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ "/api/runs": () => jsonResponse({ detail: "no", code }, status) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await startWithKey();
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(FakeEventSource.all).toHaveLength(0);
    expect(screen.getByRole("button", { name: S.runAgain })).toBeEnabled();
  });

  it("says when a run could not start", async () => {
    renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ "/api/runs": () => jsonResponse({ detail: "down", code: "llm_unavailable" }, 503) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await startWithKey();
    expect(await screen.findByText(S.toastFailed)).toBeInTheDocument();
  });

  it("follows a started run over SSE and refreshes everything when it is done", async () => {
    const { fetchMock } = renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ "/api/runs": () => jsonResponse({ run_id: 8 }, 202) }),
    });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await startWithKey();
    await waitFor(() => {
      expect(FakeEventSource.all).toHaveLength(1);
    });
    const es = FakeEventSource.all[0];
    expect(es.url).toMatch(/\/api\/runs\/8\/events$/);
    expect(screen.getByRole("button", { name: S.runAgain })).toBeDisabled();
    expect(screen.getByText(fill(S.fromRun, { id: 7 }))).toBeInTheDocument();
    act(() => {
      es.emit("stock_start", { ticker: "HDFCBANK", index: 1, total: 40 }, 1);
      es.emit("stock_done", { ticker: "HDFCBANK" }, 2);
      es.emit("stock_done", { ticker: "T02" }, 3);
      es.emit("stock_done", { ticker: "T02" }, 4); // the same stock twice counts once
      es.emit("cost", { ...RUN.cost, inr: 42 }, 5);
    });
    expect(screen.getByRole("heading", { name: "Run #8 · 2 of 40 stocks" })).toBeInTheDocument();
    expect(screen.getByText("₹42 so far")).toBeInTheDocument();
    const before = calls(fetchMock, FORECASTS_PATH);
    act(() => {
      es.emit("done", { run_id: 8, status: "done" }, 6);
    });
    expect(await screen.findByText(fill(S.toastDone, { id: 8 }))).toBeInTheDocument();
    await waitFor(() => {
      expect(calls(fetchMock, FORECASTS_PATH)).toBe(before + 1);
    });
    expect(es.closed).toBe(true);
  });

  it("says when a run stopped early", async () => {
    renderHome({ path: "/?admin=1", routes: homeRoutes({ "/api/runs": () => jsonResponse({ run_id: 8 }, 202) }) });
    await userEvent.click(await screen.findByRole("button", { name: S.runAgain }));
    await startWithKey();
    await waitFor(() => {
      expect(FakeEventSource.all).toHaveLength(1);
    });
    act(() => {
      FakeEventSource.all[0].emit("done", { run_id: 8, status: "partial" }, 1);
    });
    expect(await screen.findByText(S.toastStopped)).toBeInTheDocument();
  });

  it("follows a run found running on load", async () => {
    renderHome({
      path: "/?admin=1",
      routes: homeRoutes({ [RUNS_PATH]: () => jsonResponse({ runs: [RUNNING, RUN] }) }),
    });
    expect(await screen.findByRole("heading", { name: "Run #8 · 3 of 40 stocks" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: S.runAgain })).toBeDisabled();
    await waitFor(() => {
      expect(FakeEventSource.all.at(-1)?.url).toMatch(/\/api\/runs\/8\/events$/);
    });
  });

  it("polls the run when the stream gives up, until it is no longer running", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    let status: Run["status"] = "running";
    renderHome({
      routes: homeRoutes({
        [RUNS_PATH]: () => jsonResponse({ runs: [RUNNING] }),
        "/api/runs/8": () => jsonResponse({ ...RUNNING, status }),
      }),
    });
    await act(() => vi.advanceTimersByTimeAsync(10));
    expect(FakeEventSource.all.length).toBeGreaterThan(0);
    for (const delay of [1_000, 2_000, 4_000, 0]) {
      act(() => {
        FakeEventSource.all.at(-1)?.drop();
      });
      await act(() => vi.advanceTimersByTimeAsync(delay));
    }
    await act(() => vi.advanceTimersByTimeAsync(RUN_POLL_MS));
    expect(screen.getByRole("heading", { name: "Run #8 · 3 of 40 stocks" })).toBeInTheDocument();
    status = "done";
    await act(() => vi.advanceTimersByTimeAsync(RUN_POLL_MS));
    expect(screen.getByText(fill(S.toastDone, { id: 8 }))).toBeInTheDocument();
  });

  it("keeps polling quietly while the run cannot be fetched", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    renderHome({ routes: homeRoutes({ [RUNS_PATH]: () => jsonResponse({ runs: [RUNNING] }) }) });
    await act(() => vi.advanceTimersByTimeAsync(10));
    for (const delay of [1_000, 2_000, 4_000, 0]) {
      act(() => {
        FakeEventSource.all.at(-1)?.drop();
      });
      await act(() => vi.advanceTimersByTimeAsync(delay));
    }
    await act(() => vi.advanceTimersByTimeAsync(RUN_POLL_MS * 2));
    expect(screen.getByRole("heading", { name: "Run #8 · 3 of 40 stocks" })).toBeInTheDocument();
  });
});

describe("Home states (spec 20)", () => {
  const noRun = () => jsonResponse({ detail: "No run yet.", code: "no_run_yet" }, 404);

  it("loading: skeletons in the final sizes", () => {
    renderHome({ fetchImpl: () => new Promise<Response>(() => undefined) });
    expect(document.querySelectorAll(".sk").length).toBeGreaterThan(5);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(S.greeting);
  });

  it("no run yet: offers the owner a start, then shows the team reading n of 40", async () => {
    const { fetchMock } = renderHome({
      path: "/?admin=1",
      routes: homeRoutes({
        [FORECASTS_PATH]: noRun,
        [LATEST_RUN_PATH]: noRun,
        [RUNS_PATH]: () => jsonResponse({ runs: [] }),
        "/api/runs": () => jsonResponse({ run_id: 1 }, 202),
      }),
    });
    expect(await screen.findByText(S.emptyTitle)).toBeInTheDocument();
    expect(screen.getByText(S.runNone)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: S.startRun }));
    expect(screen.getByRole("dialog")).toHaveTextContent(S.confirmBodyFirst);
    await startWithKey();
    expect(await screen.findByRole("heading", { name: "Run #1 · 0 of 40 stocks" })).toBeInTheDocument();
    await waitFor(() => {
      expect(FakeEventSource.all).toHaveLength(1);
    });
    act(() => {
      FakeEventSource.all[0].emit("stock_done", { ticker: "HDFCBANK" }, 1);
    });
    expect(screen.getByText(fill(S.reading, { done: 1, total: 40 }))).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");
    const init = posts(fetchMock)[0];
    expect(init.body).toBe("{}");
    expect(new Headers(init.headers).get("X-Run-Token")).toBe(KEY);
  });

  it("no run yet for a public visitor: no start button, and honest copy about who starts runs", async () => {
    const { fetchMock } = renderHome({ routes: homeRoutes({ [FORECASTS_PATH]: noRun }) });
    expect(await screen.findByText(S.emptyTitle)).toBeInTheDocument();
    expect(screen.getByText(S.emptyBody)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: S.startRun })).toBeNull();
    expect(posts(fetchMock)).toHaveLength(0);
  });

  it("no run yet while offline: no start button", async () => {
    renderHome({ app: { offline: true }, routes: homeRoutes({ [FORECASTS_PATH]: noRun }) });
    expect(await screen.findByText(S.emptyTitle)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: S.startRun })).toBeNull();
  });

  it("an empty list counts as no run yet", async () => {
    renderHome({ routes: homeRoutes({ [FORECASTS_PATH]: () => jsonResponse({ run: RUN, forecasts: [] }) }) });
    expect(await screen.findByText(S.emptyTitle)).toBeInTheDocument();
  });

  it("partial run: stocks without a new number say 'not ready', sit last, and can be retried alone", async () => {
    const run = { ...RUN, id: 8, status: "partial" as const, stocks_done: 38 };
    const list = forty().map((f, i) => ({ ...f, run_id: i < 2 ? 7 : 8 }));
    const { fetchMock } = renderHome({
      path: "/?admin=1",
      routes: homeRoutes({
        [FORECASTS_PATH]: () => jsonResponse({ run, forecasts: list }),
        [LATEST_RUN_PATH]: () => jsonResponse(run),
        "/api/runs": () => jsonResponse({ run_id: 9 }, 202),
      }),
    });
    await table();
    expect(screen.getByText(fill(S.doneCount, { done: 38, total: 40 }))).toBeInTheDocument();
    expect(screen.getAllByText(S.notReady)).toHaveLength(2);
    expect(screen.getByRole("link", { name: fill(S.rowNameNotReady, { name: "HDFC Bank", rank: 39 }) })).toBeVisible();
    expect(screen.getByText(fill(S.partial, { names: "HDFC Bank, T02 Ltd", n: 38 }))).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Run #8 partly done · 09:36 IST" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: S.retry }));
    expect(screen.getByRole("dialog")).toHaveTextContent(fill(S.confirmRetry, { names: "HDFCBANK, T02" }));
    await startWithKey();
    const init = posts(fetchMock)[0];
    expect(JSON.parse(init.body as string)).toEqual({ tickers: ["HDFCBANK", "T02"] });
  });

  it("error: the table card says so with Try again; the other cards still load", async () => {
    let fail = true;
    renderHome({
      routes: homeRoutes({
        [FORECASTS_PATH]: () =>
          fail ? jsonResponse({ detail: "no", code: "bad_request" }, 400) : jsonResponse(FORECASTS),
      }),
    });
    expect(await screen.findByText(S.forecastsError)).toBeInTheDocument();
    expect(screen.getByText("Code: bad_request")).toBeInTheDocument();
    expect(await screen.findByText("₹10,01,240")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: S.tryAgain }));
    expect(await table()).toBeInTheDocument();
  });

  it("API down: every card shows its error and the page never goes blank", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    const { fetchMock } = renderHome({ fetchImpl: () => Promise.reject(new TypeError("Failed to fetch")) });
    await act(() => vi.advanceTimersByTimeAsync(50));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(S.greeting);
    expect(screen.getByText(S.forecastsError)).toBeInTheDocument();
    expect(screen.getByText(S.pfError)).toBeInTheDocument();
    expect(screen.getByText(S.fakesError)).toBeInTheDocument();
    expect(screen.getByText(S.runError)).toBeInTheDocument();
    expect(screen.getByText(S.moodError)).toBeInTheDocument();
    const before = calls(fetchMock, LATEST_RUN_PATH);
    const lastRun = screen.getByRole("region", { name: S.lastRun });
    fireEvent.click(within(lastRun).getByRole("button", { name: S.tryAgain }));
    await act(() => vi.advanceTimersByTimeAsync(10));
    expect(calls(fetchMock, LATEST_RUN_PATH)).toBeGreaterThan(before);
  });

  it("offline with a cached list: shows it with an 'as of' chip and disables Run again", async () => {
    writeCache(FORECASTS_PATH, FORECASTS, new Date("2026-12-09T10:00:00Z"));
    renderHome({
      path: "/?admin=1",
      app: { offline: true },
      routes: homeRoutes({ [FORECASTS_PATH]: () => jsonResponse({ detail: "x", code: "x" }, 400) }),
    });
    expect(await screen.findByText(fill(S.asOf, { time: "15:30 IST" }))).toBeInTheDocument();
    expect(stockLinks()).toHaveLength(8);
    expect(await screen.findByRole("button", { name: S.runAgain })).toBeDisabled();
  });

  it.each([
    ["empty", S.emptyTitle],
    ["error", S.forecastsError],
  ] as const)("?state=%s forces that table state in dev", async (forced, text) => {
    renderHome({ app: { forced } });
    expect(await screen.findByText(text)).toBeInTheDocument();
  });

  it("?state=loading forces the skeleton", async () => {
    renderHome({ app: { forced: "loading" } });
    await screen.findByText(S.moodCalm);
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("Hindi", () => {
  it("changes every label and keeps tickers and numbers", async () => {
    localStorage.setItem("dost.lang", "hi");
    renderHome();
    await table();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(en.hi.greeting);
    expect(screen.getByRole("heading", { name: fill(en.hi.tableTitle, { n: 40 }) })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: en.hi.colChance })).toBeInTheDocument();
    expect(screen.getAllByText("HDFCBANK · Banking")).toHaveLength(1);
    expect(screen.getAllByRole("img", { name: "100 में से 62" })).toHaveLength(1);
    expect(await screen.findByText(en.hi.moodCalm)).toBeInTheDocument();
    expect(screen.getByText(/बुध 9 दिसंबर 2026/)).toBeInTheDocument();
  });
});
