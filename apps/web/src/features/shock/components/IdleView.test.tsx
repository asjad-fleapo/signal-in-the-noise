import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import shock from "@/i18n/strings/shock";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { Run } from "@/types";
import { FORECASTS_PATH, RUNS_PATH, presetByKey } from "./constants";
import { FakeEventSource } from "./__fixtures__/fakeEventSource";
import { FORECASTS, SHOCK_RUN, renderShock } from "./__fixtures__/harness";
import { finalResult, RATE_HIKE } from "./__fixtures__/shockEvents";

const en = shock.en;
const RUNNING = { ...finalResult(RATE_HIKE), status: "running" as const };

function routes(over: Record<string, () => Response> = {}) {
  return mockFetch({
    [FORECASTS_PATH]: () => jsonResponse(FORECASTS),
    [RUNS_PATH]: () => jsonResponse({ runs: [SHOCK_RUN] }),
    "/api/shock": () => jsonResponse({ shock_id: "shk_0003", feed_id: "fd_0142" }, 202),
    "/api/shock/shk_0003": () => jsonResponse(RUNNING),
    ...over,
  });
}

const goButton = () => screen.getByRole("button", { name: new RegExp(en.go) });
const preset = (name: string) => screen.getByRole("button", { name: new RegExp(name) });
const where = () => screen.getByTestId("where").textContent;
/** The POST bodies sent so far. */
const posts = (fetch: ReturnType<typeof mockFetch>) =>
  (fetch.mock.calls as unknown as [RequestInfo, RequestInit | undefined][])
    .filter(([, init]) => init?.method === "POST")
    .map(([, init]) => init?.body as FormData);

beforeEach(() => {
  sessionStorage.clear(); // useApi keeps the last good answer there
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  cleanup(); // unmount before un-stubbing, so a late effect never meets a missing EventSource
  vi.unstubAllGlobals();
});

describe("Market Shock, ready (frame 10)", () => {
  it("three columns: rate hike chosen with its text, seven pending steps, four chances and the guardrail", async () => {
    routes();
    renderShock("/shock");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Market Shock");
    expect(screen.getAllByRole("status")[0]).toHaveTextContent(en.pillReady);
    expect(preset(en.presetRateHike)).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue(presetByKey("rate_hike").text);
    expect(within(screen.getByRole("list", { name: en.stepsAria })).getAllByRole("listitem")).toHaveLength(7);
    const tiles = await screen.findAllByRole("link", { name: /out of 100/ });
    expect(tiles.map((a) => a.getAttribute("aria-label"))).toEqual([
      "HDFCBANK: 62 out of 100",
      "ICICIBANK: 59 out of 100",
      "RELIANCE: 58 out of 100",
      "TCS: 47 out of 100",
    ]);
    expect(screen.getByText(/Beat the NIFTY 50 by 6 Jan 2027\?/)).toBeInTheDocument();
    expect(screen.getByText(/62 out of 100 also means 38 out of 100/)).toBeInTheDocument();
    expect(await screen.findByText("23 calls · ₹9.40 · 38 s")).toBeInTheDocument();
    expect(goButton()).toBeEnabled();
  });

  it("fake fraud swaps the composer text; trick PDF shows the file chip; editing clears the preset", () => {
    routes();
    renderShock("/shock");
    fireEvent.click(preset(en.presetFakeFraud));
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue(presetByKey("fake_fraud").text);
    expect(screen.getByText(en.linkNotChecked)).toBeInTheDocument();
    fireEvent.click(preset(en.presetTrickPdf));
    expect(screen.getByText("TCS_analyst_note.pdf · 3 pages")).toBeInTheDocument();
    fireEvent.click(preset(en.presetRateHike));
    fireEvent.change(screen.getByLabelText(en.composerLabel), { target: { value: "RBI hikes!" } });
    expect(preset(en.presetRateHike)).toHaveAttribute("aria-pressed", "false");
  });

  it("one click sends only the preset and moves to the live check", async () => {
    const fetch = routes();
    renderShock("/shock");
    fireEvent.click(goButton());
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    const [body] = posts(fetch);
    expect([...body.keys()]).toEqual(["preset"]);
    expect(body.get("preset")).toBe("rate_hike");
  });

  it("an edited item sends its text, not the preset", async () => {
    const fetch = routes();
    renderShock("/shock");
    const box = screen.getByLabelText(en.composerLabel);
    fireEvent.change(box, { target: { value: "Sebi bans a broker for front running" } });
    fireEvent.click(goButton());
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    const [body] = posts(fetch);
    expect(body.get("text")).toBe("Sebi bans a broker for front running");
    expect(body.get("preset")).toBeNull();
  });

  it("a second click never starts a second check", async () => {
    let release: (r: Response) => void = () => undefined;
    const fetch = routes({ "/api/shock": () => new Promise<Response>((r) => (release = r)) as unknown as Response });
    renderShock("/shock");
    const go = goButton();
    fireEvent.click(go);
    fireEvent.click(go);
    expect(await screen.findByRole("button", { name: new RegExp(en.starting) })).toBeDisabled();
    expect(preset(en.presetFakeFraud)).toBeDisabled();
    expect(posts(fetch)).toHaveLength(1);
    await act(async () => {
      release(jsonResponse({ shock_id: "shk_0003", feed_id: "f" }, 202));
      await Promise.resolve();
    });
  });

  it("409: says a check is already running, with a link to it", async () => {
    const running: Run = {
      ...SHOCK_RUN,
      status: "running",
      shock: { id: "shk_0009", title: "x", outcome: "held", stopped_at: null, stocks_rethought: 0 },
    };
    routes({
      "/api/shock": () => jsonResponse({ code: "shock_in_progress", detail: "busy", shock_id: "shk_0009" }, 409),
      [RUNS_PATH]: () => jsonResponse({ runs: [running] }),
    });
    renderShock("/shock");
    fireEvent.click(goButton());
    expect(await screen.findByText(new RegExp(en.busyRunning))).toBeInTheDocument();
    expect(screen.getByRole("link", { name: en.watchIt })).toHaveAttribute("href", "/shock/shk_0009");
    fireEvent.click(preset(en.presetFakeFraud)); // choosing again clears the message
    expect(screen.queryByText(new RegExp(en.busyRunning))).toBeNull();
  });

  it("409 without a findable running check still says so, without a dead link", async () => {
    routes({
      "/api/shock": () => jsonResponse({ code: "shock_in_progress", detail: "busy" }, 409),
      [RUNS_PATH]: () => jsonResponse({ detail: "down", code: "x" }, 500),
    });
    renderShock("/shock");
    fireEvent.click(goButton());
    expect(await screen.findByText(new RegExp(en.busyRunning))).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: en.watchIt })).toBeNull();
  });

  it("409 while a full run writes forecasts", async () => {
    routes({ "/api/shock": () => jsonResponse({ code: "run_in_progress", detail: "busy" }, 409) });
    renderShock("/shock");
    fireEvent.click(goButton());
    expect(await screen.findByText(en.busyFullRun)).toBeInTheDocument();
  });

  it.each([
    ["file_too_large", 413, en.errSize],
    ["unsupported_file", 415, en.errType],
    ["llm_unavailable", 503, en.sendFailed],
  ])("%s: a toast, the form stays filled, and Try again sends once more", async (code, status, message) => {
    const fetch = routes({ "/api/shock": () => jsonResponse({ code, detail: "no" }, status) });
    renderShock("/shock");
    fireEvent.click(goButton());
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue(presetByKey("rate_hike").text);
    fireEvent.click(screen.getByRole("button", { name: en.tryAgain }));
    await waitFor(() => {
      expect(posts(fetch)).toHaveLength(2);
    });
  });

  it("presenter keys: 1–3 pick a sample outside text fields; Ctrl + Enter starts the check", async () => {
    const fetch = routes();
    renderShock("/shock");
    fireEvent.keyDown(document.body, { key: "2" });
    expect(preset(en.presetFakeFraud)).toHaveAttribute("aria-pressed", "true");
    fireEvent.keyDown(screen.getByLabelText(en.composerLabel), { key: "3" });
    expect(preset(en.presetFakeFraud)).toHaveAttribute("aria-pressed", "true");
    fireEvent.keyDown(document.body, { key: "3", altKey: true });
    fireEvent.keyDown(document.body, { key: "9" });
    expect(preset(en.presetFakeFraud)).toHaveAttribute("aria-pressed", "true");
    fireEvent.keyDown(document.body, { key: "Enter", ctrlKey: true });
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    expect(posts(fetch)[0].get("preset")).toBe("fake_fraud");
  });

  it("empty composer: button disabled with the hint", () => {
    routes();
    renderShock("/shock");
    fireEvent.change(screen.getByLabelText(en.composerLabel), { target: { value: "" } });
    expect(goButton()).toBeDisabled();
    expect(screen.getByText(en.errEmpty)).toBeInTheDocument();
  });

  it("offline: the pill says so and the button is disabled", () => {
    routes();
    renderShock("/shock", { app: { offline: true } });
    expect(screen.getAllByRole("status")[0]).toHaveTextContent(en.pillOffline);
    expect(goButton()).toBeDisabled();
  });

  it("forecasts failed: a card in column 3, the button still works", async () => {
    routes({ [FORECASTS_PATH]: () => jsonResponse({ detail: "no", code: "no_run_yet" }, 404) });
    renderShock("/shock");
    expect(await screen.findByText(en.forecastsError)).toBeInTheDocument();
    expect(goButton()).toBeEnabled();
  });

  it("no forecasts yet: a card that points Home, and nothing to re-think", async () => {
    routes({ [FORECASTS_PATH]: () => jsonResponse({ ...FORECASTS, forecasts: [] }) });
    renderShock("/shock");
    expect(await screen.findByText(en.forecastsEmpty)).toBeInTheDocument();
    expect(goButton()).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: en.goHome }));
    expect(where()).toBe("/");
  });

  it("loading: skeleton tiles while the chances load", () => {
    mockFetch({ [FORECASTS_PATH]: () => new Promise(() => undefined) as unknown as Response });
    renderShock("/shock");
    expect(document.querySelectorAll(".sk").length).toBeGreaterThanOrEqual(4);
  });

  it("'Try again' from a broken check refills the composer with the item's text", () => {
    routes();
    renderShock("/shock", { state: { refill: "My own forward text" } });
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue("My own forward text");
    expect(preset(en.presetRateHike)).toHaveAttribute("aria-pressed", "false");
  });
});
