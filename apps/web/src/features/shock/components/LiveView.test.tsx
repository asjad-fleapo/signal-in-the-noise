import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import shock from "@/i18n/strings/shock";
import shockResult from "@/i18n/strings/shockResult";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { ShockResult } from "@/types";
import { SSE_RETRY_MS } from "@/hooks/useSSE";
import { FORECASTS_PATH, RUNS_PATH } from "./constants";
import { FakeEventSource, latestSource } from "./__fixtures__/fakeEventSource";
import { FORECASTS, SHOCK_RUN, renderShock } from "./__fixtures__/harness";
import { FAKE_FRAUD, RATE_HIKE, type Recorded, TRICK_PDF, finalResult } from "./__fixtures__/shockEvents";

const en = shock.en;
const ID = "shk_0003";

function routes(head: ShockResult | (() => Response), over: Record<string, () => Response> = {}) {
  return mockFetch({
    [FORECASTS_PATH]: () => jsonResponse(FORECASTS),
    [RUNS_PATH]: () => jsonResponse({ runs: [SHOCK_RUN] }),
    [`/api/shock/${ID}`]: typeof head === "function" ? head : () => jsonResponse(head),
    ...over,
  });
}
const running = (events: readonly Recorded[]): ShockResult => ({
  ...finalResult(events),
  id: ID,
  status: "running",
  ledger_rows_written: 0,
});
const pill = () => screen.getAllByRole("status")[0];
const stepRows = () => within(screen.getByRole("list", { name: en.stepsAria })).getAllByRole("listitem");

async function openStream() {
  await waitFor(() => {
    expect(FakeEventSource.all.length).toBeGreaterThan(0);
  });
  const es = latestSource();
  act(() => {
    es.open();
  });
  return es;
}

beforeEach(() => {
  sessionStorage.clear();
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  vi.useRealTimers();
  cleanup(); // unmount before un-stubbing, so a late effect never meets a missing EventSource
  vi.unstubAllGlobals();
});

describe("Market Shock, checking (frame 11)", () => {
  it("a reload mid-run rebuilds the screen from the replay: item locked, steps, chat, grey chances", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    expect(await screen.findByText(en.locked)).toBeInTheDocument();
    expect(screen.getByText(RATE_HIKE.length > 0 ? finalResult(RATE_HIKE).item.title : "")).toBeInTheDocument();
    const es = await openStream();
    const cut = RATE_HIKE.findIndex((e) => e.event === "turn" && e.data.turn.id === "t_hdfc_bull_1") + 1;
    act(() => {
      es.play(RATE_HIKE, 0, cut);
    });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(`Market Shock · check ${ID}`);
    expect(pill()).toHaveTextContent("Running · step 5 of 7");
    expect(stepRows()[4]).toHaveAttribute("aria-current", "step");
    expect(screen.getByText(en.storyReal)).toBeInTheDocument();
    expect(screen.getByText("Step 5 of 7")).toBeInTheDocument();
    expect(screen.getByText("4 done · 1 running · 2 to go")).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Bear" })).toHaveTextContent("deposit costs go up first");
    expect(screen.getByText("HDFCBANK Ltd")).toBeInTheDocument();
    expect(screen.getByText("stock 1 of 2", { exact: false })).toBeInTheDocument();
    const tiles = within(screen.getByRole("list", { name: en.beforeHeader })).getAllByRole("listitem");
    expect(tiles.map((li) => li.textContent)).toEqual(["HDFCBANK62was", "ICICIBANK59was"]);
    expect(screen.getByText("₹3.40")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.checking })).toBeDisabled();
  });

  it("the new receipt chip opens the receipt drawer (?receipt=S7) and closes it", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    const cut = RATE_HIKE.findIndex((e) => e.event === "receipt") + 1;
    act(() => {
      es.play(RATE_HIKE, 0, cut);
    });
    fireEvent.click(within(stepRows()[3]).getByRole("button", { name: /RBI press release/ }));
    expect(screen.getByTestId("where")).toHaveTextContent(`/shock/${ID}?receipt=S7`);
    const dialog = screen.getByRole("dialog", { name: "RBI press release" });
    fireEvent.click(within(dialog).getByRole("button", { name: /close/i }));
    expect(screen.getByTestId("where")).toHaveTextContent(`/shock/${ID}`);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("before step 5 the team waits; a diff turns its own tile, the rest stay 'was'", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(RATE_HIKE, 0, 5);
    });
    expect(screen.getByText(en.teamWaits)).toBeInTheDocument();
    const cut = RATE_HIKE.findIndex((e) => e.event === "diff") + 1;
    act(() => {
      es.play(RATE_HIKE, 5, cut);
    });
    const tiles = within(screen.getByRole("list", { name: en.beforeHeader })).getAllByRole("listitem");
    expect(tiles[0]).toHaveTextContent("▼ 8");
    expect(tiles[1]).toHaveTextContent(`59${en.was}`);
  });

  it("the whole run ends on the result after the hold, and the stream is closed", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(RATE_HIKE);
    });
    expect(await screen.findByText("Real news. We re-thought 2 stocks.", {}, { timeout: 2_000 })).toBeInTheDocument();
    expect(es.closed).toBe(true);
    expect(pill()).toHaveTextContent(en.pillDone);
  });

  it("fake fraud: step 3 red, 4–7 'Not needed', no chat, 3 calls · ₹0.60, then the fake result", async () => {
    routes(running(FAKE_FRAUD));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(FAKE_FRAUD);
    });
    expect(stepRows()[2]).toHaveClass("fail");
    expect(
      stepRows()
        .slice(3)
        .every((li) => li.textContent.includes(en.notNeeded)),
    ).toBe(true);
    expect(pill()).toHaveTextContent("Stopped at step 3");
    expect(screen.getByText("Stopped at step 3. Nothing changes.")).toBeInTheDocument();
    expect(screen.getByText(en.teamSkipped)).toBeInTheDocument();
    expect(screen.getByText(en.unchanged)).toBeInTheDocument();
    expect(screen.getByText("₹0.60")).toBeInTheDocument();
    expect(screen.getByText("3 calls")).toBeInTheDocument();
    expect(await screen.findByText("Fake. We stopped it at step 3.", {}, { timeout: 2_000 })).toBeInTheDocument();
  });

  it("trick PDF: step 2 stops with 0 calls · ₹0", async () => {
    routes(running(TRICK_PDF));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(TRICK_PDF);
    });
    expect(stepRows()[1]).toHaveClass("fail");
    expect(screen.getByText("₹0.00")).toBeInTheDocument();
    expect(screen.getByText("0 calls")).toBeInTheDocument();
    expect(await screen.findByText("A trick. We stopped it at step 2.", {}, { timeout: 2_000 })).toBeInTheDocument();
  });

  it("a finished check opens straight on its result without a stream", async () => {
    routes({ ...finalResult(RATE_HIKE), outcome: "held" });
    renderShock(`/shock/${ID}`);
    expect(await screen.findByText(shockResult.en.heroHeld)).toBeInTheDocument();
    expect(FakeEventSource.all).toHaveLength(0);
  });

  it("a fresh submit opens the stream at once and says it is connecting", () => {
    routes(() => new Promise(() => undefined) as unknown as Response);
    renderShock(`/shock/${ID}`, { state: { startedAt: Date.now() } });
    expect(pill()).toHaveTextContent(en.pillConnecting);
    expect(screen.getByText(en.loadingCheck)).toBeInTheDocument();
    expect(FakeEventSource.all).toHaveLength(1);
  });

  it("a dropped stream says 'Reconnecting…' and keeps everything on screen", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(RATE_HIKE, 0, 12);
      es.drop();
    });
    expect(pill()).toHaveTextContent(en.pillRetry);
    expect(within(stepRows()[2]).getByText("RBI website")).toBeInTheDocument();
  });

  it("after the retries fail: 'Live updates paused', then the error card if the API stays down", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let up = true;
    routes(() =>
      up ? jsonResponse(running(RATE_HIKE)) : (Promise.reject(new TypeError("down")) as unknown as Response),
    );
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    act(() => {
      es.play(RATE_HIKE, 0, 12);
      es.drop();
    });
    up = false;
    for (const ms of SSE_RETRY_MS) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
      act(() => {
        latestSource().drop();
      });
    }
    expect(pill()).toHaveTextContent(en.pillPaused);
    expect(screen.getByText(en.paused)).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(await screen.findByText(en.errorNone)).toBeInTheDocument();
  });

  it("a server error: the running step turns amber and the card offers Try again with the item", async () => {
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    const cut = RATE_HIKE.findIndex((e) => e.event === "step" && e.data.step === "debate") + 1;
    act(() => {
      es.play(RATE_HIKE, 0, cut);
      es.emit("error", { code: "llm_timeout", detail: "slow" }, 999);
    });
    expect(await screen.findByText(en.errorNone)).toBeInTheDocument();
    expect(pill()).toHaveTextContent(en.pillBroken);
    expect(stepRows()[4]).toHaveTextContent(en.brokeStep);
    expect(screen.queryByText(en.locked)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: en.tryAgain }));
    expect(screen.getByTestId("where")).toHaveTextContent("/shock");
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue(finalResult(RATE_HIKE).item.title);
  });

  it("a break after some stocks were saved points to the report card", async () => {
    routes({ ...running(RATE_HIKE), status: "failed", ledger_rows_written: 2 });
    renderShock(`/shock/${ID}`);
    expect(
      await screen.findByText("It broke part-way. 2 stocks were updated before that. See the report card."),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: en.seeReport }));
    expect(screen.getByTestId("where")).toHaveTextContent("/report-card");
  });

  it("404: 'We can't find that check.' with the way back", async () => {
    routes(() => jsonResponse({ detail: "no", code: "not_found" }, 404));
    renderShock(`/shock/${ID}`);
    expect(await screen.findByText(en.notFound, { selector: "h2, p, div" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: en.newCheck }));
    expect(screen.getByTestId("where")).toHaveTextContent("/shock");
  });

  it("a malformed id is refused before any request", () => {
    const fetch = routes(running(RATE_HIKE));
    renderShock("/shock/../../api/admin");
    renderShock("/shock/sh-1");
    expect(screen.getAllByText(en.newCheck).length).toBeGreaterThan(0);
    expect(
      fetch.mock.calls.some(([url]) => (url instanceof Request ? url.url : url.toString()).includes("/api/shock/")),
    ).toBe(false);
    expect(FakeEventSource.all).toHaveLength(0);
  });

  it("Hindi chrome, English agent text", async () => {
    localStorage.setItem("dost.lang", "hi");
    routes(running(RATE_HIKE));
    renderShock(`/shock/${ID}`);
    const es = await openStream();
    const cut =
      RATE_HIKE.findIndex((e) => e.event === "turn" && e.data.turn.id === "t_hdfc_bear_1" && !e.data.state) + 1;
    act(() => {
      es.play(RATE_HIKE, 0, cut);
    });
    expect(screen.getByText(shock.hi.col1LiveLabel)).toBeInTheDocument();
    expect(screen.getByText(/deposit costs go up first/)).toBeInTheDocument();
    localStorage.removeItem("dost.lang");
  });
});
