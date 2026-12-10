import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/behind";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import BehindScenes from "./BehindScenes";
import { DETAIL, FULL, HEALTH, RUNS, run } from "./components/__fixtures__/behind";

const S = strings.en;
type Routes = Parameters<typeof mockFetch>[0];

class FakeEventSource extends EventTarget {
  static all: FakeEventSource[] = [];
  constructor(public url: string) {
    super();
    FakeEventSource.all.push(this);
  }
  close() {
    /* nothing to release */
  }
  emit(name: string, data: unknown, id: number) {
    this.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data), lastEventId: String(id) }));
  }
}

const ROUTES: Routes = {
  "/api/runs/latest": () => jsonResponse(FULL),
  "/api/runs?limit=10": () => jsonResponse(RUNS),
  "/api/runs/7": () => jsonResponse(DETAIL),
  "/health": () => jsonResponse(HEALTH),
};

function renderPage(routes: Routes = ROUTES, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  const fetch = mockFetch(routes);
  render(
    <LangProvider>
      <MemoryRouter initialEntries={["/behind"]}>
        <BehindScenes />
      </MemoryRouter>
    </LangProvider>,
  );
  return fetch;
}

function tile(id: string): HTMLElement {
  const section = screen.getByTestId(id).closest("section");
  if (!section) throw new Error(`no tile around ${id}`);
  return section;
}
const posts = (fetch: ReturnType<typeof mockFetch>) =>
  fetch.mock.calls.filter((args) => (args as unknown[] as [unknown, RequestInit?])[1]?.method === "POST");
const runButton = () => screen.getByRole("button", { name: /Run all 40 again|Running…|Starting…|Start the first run/ });

beforeEach(() => {
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
});

describe("BehindScenes", { timeout: 20_000 }, () => {
  it("shows the six tiles straight from the run's measured cost, and cost per stock = cost ÷ 40", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 1, name: "What run #7 cost, and how the team worked" }));
    await screen.findByTestId("tile-calls");
    expect(tile("tile-calls")).toHaveTextContent("Model calls412about 10 per stock");
    expect(tile("tile-tokens")).toHaveTextContent("3.1M in+ 0.42M out (tokens)");
    expect(tile("tile-cost")).toHaveTextContent("Cost of run #7₹186about $2.19");
    expect(tile("tile-time")).toHaveTextContent("6 min 40 s");
    expect(tile("tile-cache")).toHaveTextContent("61%");
    expect(tile("tile-per")).toHaveTextContent("₹4.65₹186 ÷ 40 stocks");
    expect(screen.getByRole("region", { name: "Model calls" })).toBeInTheDocument();
    expect(screen.getByTestId("header-note")).toHaveTextContent("Run #7 took 6 min 40 sand cost ₹186 in model calls.");
  });

  it("draws HDFCBANK's seven lanes with Bull and Bear side by side and cached segments hatched", async () => {
    renderPage();
    const svg = await screen.findByRole("img", { name: /^Timeline for HDFCBANK/ });
    expect(svg.getAttribute("aria-label")).toBe(
      "Timeline for HDFCBANK: Research 12 s, Bull 6.8 s, Bear 7.6 s, Skeptic 5.5 s, Checker 6.4 s, Judge 4.8 s, Explain 4.9 s. Total 41 s.",
    );
    expect(svg.querySelectorAll("g[data-lane]")).toHaveLength(7);
    expect(svg.querySelectorAll('[data-cached="true"]')).toHaveLength(3);
    const bull = svg.querySelector('[data-lane="bull"] rect');
    const bear = svg.querySelector('[data-lane="bear"] rect');
    expect(bull?.getAttribute("x")).toBe(bear?.getAttribute("x"));
    expect(screen.getByTestId("parallel-box")).toBeInTheDocument();
    expect(screen.getByTestId("saved")).toHaveTextContent("Bull and Bear side by side: saves 6.8 s");
    expect(screen.getByTestId("tl-meta")).toHaveTextContent("41 s · 11 calls");
    // The same stages as a table for screen readers.
    const table = screen.getByRole("table", { name: /Stages for HDFCBANK/ });
    expect(within(table).getAllByRole("row")).toHaveLength(11);
    expect(within(table).getAllByText("From cache")).toHaveLength(3);
  });

  it("redraws the timeline for the picked stock without navigating", async () => {
    renderPage();
    const picker = await screen.findByRole("combobox", { name: "Stock" });
    expect(
      within(picker)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["TCS", "HDFCBANK"]);
    await userEvent.selectOptions(picker, "TCS");
    const svg = screen.getByRole("img", { name: /^Timeline for TCS/ });
    expect(svg.getAttribute("aria-label")).toContain("Skeptic not in this run");
    expect(svg.querySelectorAll('[data-cached="true"]')).toHaveLength(0);
  });

  it("lists the full run and the three shocks oldest first, the trick PDF at 0 calls and ₹0", async () => {
    renderPage();
    const full = await screen.findByTestId("run-7");
    const rows = full.parentElement?.querySelectorAll("tr") ?? [];
    expect([...rows].map((r) => r.getAttribute("data-testid"))).toEqual(["run-7", "run-8", "run-9", "run-10"]);
    expect(full).toHaveTextContent("#7 · Full run 15:30Done · 40 of 40 stocks412₹1866 min 40 s");
    expect(screen.getByTestId("run-8")).toHaveTextContent(
      "shk_0003 · Rate hike 15:42Real · 4 stocks re-thought23₹9.4038 s",
    );
    expect(screen.getByTestId("run-9")).toHaveTextContent("Stopped at “Is it real?” · nothing changed3₹0.604.2 s");
    expect(screen.getByTestId("run-10")).toHaveTextContent("Stopped at Scan · no model saw the file0₹00.3 s");
    expect(within(full).getByRole("link")).toHaveAttribute("href", "/report-card");
    expect(within(screen.getByTestId("run-10")).getByRole("link")).toHaveAttribute("href", "/shock/shk_0005");
    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      expect.arrayContaining(["Run", "Calls", "Cost", "Time"]),
    );
  });

  it("declares both models and every data source from /health, never the key", async () => {
    renderPage();
    expect(await screen.findByText("API is up")).toBeInTheDocument();
    expect(screen.getByTestId("model-line")).toHaveTextContent("mesh · openai/gpt-4.1-mini · Judge and Skeptic");
    expect(screen.getByTestId("model-cheap")).toHaveTextContent("mesh · openai/gpt-4.1-nano · every other agent");
    expect(screen.getByText(/API key set \(never shown\)/)).toBeInTheDocument();
    expect(screen.getByText(/Paper trades only/)).toBeInTheDocument();
    expect(screen.getByTestId("src-prices")).toHaveTextContent("NSE pricesDelayedlast fetched 15:30 IST");
    expect(screen.getByTestId("src-filings")).toHaveTextContent("Saved copynot fetched since the API started");
    expect(screen.getByTestId("src-rbi")).toHaveTextContent("Not reachablelast fetched 15:41 IST");
    expect(screen.getByTestId("src-news")).toHaveTextContent("n/anot fetched since the API started");
  });

  it("shows one model when both tiers are the same and says when no key is set", async () => {
    renderPage({
      ...ROUTES,
      "/health": () =>
        jsonResponse({ ...HEALTH, llm: { provider: "mesh", model: "m", model_cheap: "m", api_key_set: false } }),
    });
    expect(await screen.findByText(/No API key set/)).toBeInTheDocument();
    expect(screen.getByTestId("model-line")).toHaveTextContent(/^mesh · m$/);
    expect(screen.queryByTestId("model-cheap")).toBeNull();
  });

  it("prints the last seven log lines with IST times and the guardrail", async () => {
    renderPage();
    const log = await screen.findByTestId("run-log");
    expect(log.children).toHaveLength(7);
    expect(log).not.toHaveTextContent("Run started");
    expect(log).toHaveTextContent("15:30:00 Run committed.");
    expect(screen.getByText("run #7 · last 7 lines")).toBeInTheDocument();
    expect(screen.getByText(/A chance is not a promise/)).toBeInTheDocument();
  });

  it("asks before running, states the measured cost, and sends nothing on 'Not now'", async () => {
    const fetch = renderPage();
    await screen.findByTestId("run-7");
    await userEvent.click(runButton());
    const dialog = screen.getByRole("dialog", { name: "Run all 40 stocks again?" });
    expect(dialog).toHaveTextContent("The last full run took about 6 min 40 s and cost about ₹186 in model calls.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Not now" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posts(fetch)).toHaveLength(0);
  });

  it("starts one run, counts n of 40 from the stream, ticks the tiles, then refetches when done", async () => {
    let started = false;
    const fetch = renderPage({
      ...ROUTES,
      "/api/runs": () => {
        started = true;
        return jsonResponse({ run_id: 11 }, 202);
      },
      "/api/runs/latest": () => jsonResponse(started ? run({ id: 11 }) : FULL),
      "/api/runs/11": () => jsonResponse({ ...DETAIL, id: 11 }),
    });
    await screen.findByTestId("run-7");
    await userEvent.click(runButton());
    const yes = screen.getByRole("button", { name: "Yes, run" });
    await userEvent.click(yes);
    await waitFor(() => {
      expect(FakeEventSource.all).toHaveLength(1);
    });
    expect(posts(fetch)).toHaveLength(1);
    expect(runButton()).toBeDisabled();
    // A second confirm while one is running sends nothing.
    await userEvent.click(runButton());
    expect(posts(fetch)).toHaveLength(1);

    const es = FakeEventSource.all[0];
    expect(es.url).toContain("/api/runs/11/events");
    act(() => {
      es.emit("stock_start", { ticker: "TCS", index: 1, total: 40 }, 1);
      es.emit("stock_done", { ticker: "TCS" }, 2);
      es.emit("stock_done", { ticker: "TCS" }, 3);
      es.emit("stock_done", { ticker: "INFY" }, 4);
      es.emit("cost", { ...FULL.cost, llm_calls: 21, inr: 9.5 }, 5);
    });
    expect(runButton()).toHaveTextContent("Running… 2 of 40");
    expect(screen.getByTestId("tile-calls")).toHaveTextContent("21");
    expect(screen.getByTestId("tile-cost")).toHaveTextContent("₹9.50");
    expect(tile("tile-cost")).toHaveTextContent("Cost of run #11");

    act(() => {
      es.emit("done", { run_id: 11, status: "done" }, 6);
    });
    expect(await screen.findByText("Run #11 finished.")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: /run #11/ })).toBeInTheDocument();
  });

  it("handles 409: starts nothing new and follows the run already going", async () => {
    let busy = false;
    const fetch = renderPage({
      ...ROUTES,
      "/api/runs": () => {
        busy = true;
        return jsonResponse({ detail: "A run is already going.", code: "run_in_progress" }, 409);
      },
      "/api/runs?limit=10": () =>
        jsonResponse({ runs: busy ? [run({ id: 12, status: "running", stocks_done: 12 }), ...RUNS.runs] : RUNS.runs }),
    });
    await screen.findByTestId("run-7");
    await userEvent.click(runButton());
    await userEvent.click(screen.getByRole("button", { name: "Yes, run" }));
    expect(await screen.findByText("A run is already going. Following it.")).toBeInTheDocument();
    await waitFor(() => {
      expect(runButton()).toHaveTextContent("Running… 12 of 40");
    });
    expect(posts(fetch)).toHaveLength(1);
    expect(FakeEventSource.all.at(-1)?.url).toContain("/api/runs/12/events");
    act(() => {
      FakeEventSource.all.at(-1)?.emit("done", { run_id: 12, status: "partial" }, 1);
    });
    expect(await screen.findByText("The run stopped before the end.")).toBeInTheDocument();
  });

  it("says so when the run could not be started", async () => {
    renderPage({ ...ROUTES, "/api/runs": () => jsonResponse({ detail: "boom", code: "llm_unavailable" }, 503) });
    await screen.findByTestId("run-7");
    await userEvent.click(runButton());
    await userEvent.click(screen.getByRole("button", { name: "Yes, run" }));
    expect(await screen.findByText("Couldn't start the run. Try again.")).toBeInTheDocument();
    expect(runButton()).toBeEnabled();
  });

  it.each([
    [401, "run_token_required", S.toastLocked],
    [403, "run_token_invalid", S.toastBadKey],
    [429, "run_cooldown", S.toastCooldown],
    [429, "daily_spend_cap", S.toastCap],
  ])("a %i %s says why the run was refused (only the owner starts paid runs)", async (status, code, message) => {
    renderPage({ ...ROUTES, "/api/runs": () => jsonResponse({ detail: "no", code }, status) });
    await screen.findByTestId("run-7");
    await userEvent.click(runButton());
    await userEvent.click(screen.getByRole("button", { name: "Yes, run" }));
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(runButton()).toBeEnabled();
  });

  it("with the API down: 'API not reachable', the button disabled and n/a instead of figures", async () => {
    const down = () => {
      throw new TypeError("Failed to fetch");
    };
    renderPage({ "/api/runs/latest": down, "/api/runs?limit=10": down, "/health": down });
    expect(await screen.findByText("API not reachable")).toBeInTheDocument();
    expect(runButton()).toBeDisabled();
    expect(await screen.findByText("Couldn't load the run")).toBeInTheDocument();
    expect(screen.getByTestId("tile-calls")).toHaveTextContent("n/a");
    expect(screen.getByTestId("tile-per")).toHaveTextContent("n/a");
    expect(screen.getByTestId("model-line")).toHaveTextContent("n/a");
    expect(screen.getByTestId("src-prices")).toHaveTextContent("n/a");
  });

  it("before the first run: zeros, an empty state and 'Start the first run'", async () => {
    renderPage({
      ...ROUTES,
      "/api/runs/latest": () => jsonResponse({ detail: "No run yet.", code: "no_run_yet" }, 404),
      "/api/runs?limit=10": () => jsonResponse({ runs: [] }),
    });
    expect(await screen.findByText("No research yet. Start the first run.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("What a run costs, and how the team works");
    expect(screen.getByTestId("tile-calls")).toHaveTextContent("0");
    expect(screen.getByTestId("tile-cost")).toHaveTextContent("₹0");
    expect(screen.getByTestId("tile-per")).toHaveTextContent("n/a");
    expect(tile("tile-cost")).toHaveTextContent("Cost of a run");
    expect(await screen.findByText("No runs yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Start the first run" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("No run has been measured yet");
  });

  it("names a partial run, and copes with a run whose detail failed or has no stages", async () => {
    renderPage({
      ...ROUTES,
      "/api/runs/latest": () => jsonResponse(run({ status: "partial", stocks_done: 38 })),
      "/api/runs/7": () => jsonResponse({ detail: "bad", code: "unknown_run" }, 404),
    });
    expect(
      await screen.findByText("Run #7 finished 38 of 40 stocks. The log says what happened to the rest."),
    ).toBeInTheDocument();
    expect(await screen.findByText("Couldn't load the run")).toBeInTheDocument();
    expect(screen.getByText("No log lines saved for this run.")).toBeInTheDocument();
  });

  it("says when the run saved no timeline", async () => {
    renderPage({ ...ROUTES, "/api/runs/7": () => jsonResponse({ ...DETAIL, stages: [], log: [] }) });
    expect(await screen.findByText("No timeline saved in run #7.")).toBeInTheDocument();
  });

  it("reads in Hindi, with agent names, tickers and the model id left as they are", async () => {
    renderPage(ROUTES, "hi");
    expect(await screen.findByRole("heading", { level: 1, name: strings.hi.title.replace("{id}", "7") }));
    expect(await screen.findByText("API चालू है")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /^HDFCBANK की समय-रेखा: Research/ })).toBeInTheDocument();
    expect(screen.getByTestId("tile-time")).toHaveTextContent("6 मि 40 से");
    expect(S.runAgain).toBe("Run all {total} again");
  });
});
