import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import { LangProvider } from "@/i18n";
import stateStrings from "@/i18n/strings/state";
import { saveConsent } from "@/lib/consent";
import { FEED, MARKET_STRIP, PORTFOLIO, RUN, jsonResponse, mockFetch } from "@/test/fixtures";
import AppShell from "./AppShell";
import { useShellData } from "./ShellData";

function renderShell(path = "/") {
  return render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="*" element={<p>page body</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </LangProvider>,
  );
}

const NAV_LABELS = [
  en["nav.home"],
  en["nav.research"],
  en["nav.report"],
  en["nav.news"],
  en["nav.shock"],
  en["nav.portfolio"],
  en["nav.explain"],
  en["nav.behind"],
];

beforeEach(() => {
  saveConsent("en"); // these tests are about the unlocked shell; the consent gate has its own file
});

describe("AppShell", () => {
  it("shows every sidebar nav link with its route", () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    const nav = screen.getByRole("navigation", { name: en["nav.aria"] });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual(NAV_LABELS);
    expect(within(nav).getByRole("link", { name: en["nav.research"] })).toHaveAttribute("href", "/research/HDFCBANK");
    expect(within(nav).getByRole("link", { name: en["nav.report"] })).toHaveAttribute("href", "/report-card");
  });

  it("always shows the guardrail footer disclaimer", () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent(en["guard.footerLead"]);
    expect(footer).toHaveTextContent(en["guard.footer"]);
  });

  it("renders the market strip from /api/market", async () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    expect(await screen.findByText("26,142.35")).toBeInTheDocument();
    expect(screen.getByText("NIFTY 50")).toBeInTheDocument();
    expect(screen.getByText("▲ 0.42%")).toBeInTheDocument();
    expect(screen.getByText("▼ 0.21%")).toBeInTheDocument();
    expect(screen.getByText(/9 Dec, 15:30 IST/)).toHaveTextContent(en["top.closed"]);
  });

  it("flags stale prices", async () => {
    mockFetch({ "/api/market": () => jsonResponse({ ...MARKET_STRIP, stale: true }) });
    renderShell();
    expect(await screen.findByText(new RegExp(`^${en["top.old"]} · \\d+ min old$`))).toBeInTheDocument();
  });

  it("says prices are unavailable when the market call fails", async () => {
    mockFetch({ "/api/market": () => jsonResponse({ detail: "down", code: "price_fetch_failed" }, 502) });
    renderShell();
    expect(await screen.findByText(en["top.unavailable"])).toBeInTheDocument();
  });

  it("shows honest empty states while later-phase APIs do not exist", async () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    expect(await screen.findByText(en["side.noRun"])).toBeInTheDocument();
    expect(screen.getByText(en["side.notStarted"])).toBeInTheDocument();
  });

  it.each([
    ["/", "home"],
    ["/research/TCS", "research"],
    ["/sources/S1", "research"],
    ["/report-card", "report"],
    ["/news", "news"],
    ["/shock/sh-1", "shock"],
    ["/portfolio/what-if", "portfolio"],
    ["/explain/TCS", "explain"],
    ["/behind", "behind"],
  ])("marks %s as nav section '%s'", (path, key) => {
    mockFetch({});
    renderShell(path);
    expect(document.body.dataset.active).toBe(key);
  });

  it("shows skeletons while the shell data loads", () => {
    mockFetch({});
    const { container } = renderShell();
    expect(container.querySelectorAll(".sk").length).toBeGreaterThan(0);
  });

  it("fills the sidebar from the last run, the portfolio and the feed", async () => {
    mockFetch({
      "/api/market": () => jsonResponse(MARKET_STRIP),
      "/api/runs/latest": () => jsonResponse(RUN),
      "/api/portfolio": () => jsonResponse(PORTFOLIO),
      "/api/feed?limit=1": () => jsonResponse(FEED),
    });
    renderShell();
    expect(await screen.findByText("#7 · 9 Dec, 09:36 IST")).toBeInTheDocument();
    expect(screen.getByText("40 of 40 stocks · ₹186 · 6 min 40 s")).toBeInTheDocument();
    expect(screen.getByText("₹10,01,240")).toBeInTheDocument();
    expect(screen.getByText("+0.12% · day 3 · not real money")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: en["nav.aria"] });
    expect(within(nav).getByRole("link", { name: new RegExp(`^${en["nav.news"]}\\s*3$`) })).toBeInTheDocument();
  });

  it("shows when the market is open and how delayed prices are", async () => {
    mockFetch({ "/api/market": () => jsonResponse({ ...MARKET_STRIP, market_open: true, delayed_minutes: 15 }) });
    renderShell();
    expect(await screen.findByText(/market open · 15 min delayed/)).toBeInTheDocument();
  });

  it("leaves out the day change when an index has none", async () => {
    mockFetch({
      "/api/market": () =>
        jsonResponse({
          ...MARKET_STRIP,
          indices: [{ key: "NIFTY50", label: "NIFTY 50", value: 26142.35, change_pct: null }],
        }),
    });
    renderShell();
    expect(await screen.findByText("26,142.35")).toBeInTheDocument();
    expect(screen.queryByText(/▲|▼/)).not.toBeInTheDocument();
  });

  it("switches the chrome to Hindi from the top bar", async () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    await userEvent.click(screen.getByRole("button", { name: "हिं" }));
    await waitFor(() => {
      expect(screen.getByRole("link", { name: hi["nav.home"] })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "हिं" })).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(screen.getByRole("button", { name: "EN" }));
    expect(screen.getByRole("link", { name: en["nav.home"] })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "EN" })).toHaveAttribute("aria-pressed", "true");
  });

  it("throws a clear error when shell parts are used outside the provider", () => {
    function Orphan() {
      useShellData();
      return null;
    }
    vi.spyOn(console, "error").mockImplementation(() => undefined); // React logs the thrown error
    expect(() => render(<Orphan />)).toThrow(/ShellDataProvider/);
  });
});

describe("AppShell states (spec 20)", () => {
  const S = stateStrings;

  /** Fetch stub: /health follows `up`, the market strip is the fixture (open market), the rest is 404. */
  function stubApi(market = { ...MARKET_STRIP, market_open: true }) {
    const api = { up: true, paths: [] as string[] };
    const fn = vi.fn((input: RequestInfo | URL) => {
      const path = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url).pathname;
      api.paths.push(path);
      if (!api.up) return Promise.reject(new TypeError("Failed to fetch"));
      if (path === "/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (path === "/api/market") return Promise.resolve(jsonResponse(market));
      return Promise.resolve(jsonResponse({ detail: "Not Found", code: "not_found" }, 404));
    });
    vi.stubGlobal("fetch", fn);
    return api;
  }

  async function advance(ms = 0) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  }

  it("shows the offline banner above main when the API stops, keeps the page, and clears it by itself", async () => {
    vi.useFakeTimers();
    const api = stubApi();
    renderShell();
    await advance();
    expect(screen.getByText("26,142.35")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    api.up = false;
    await advance(11_000); // the 10 s health poll fails, then its 1 s retry: offline in well under 15 s
    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent(S.en.offlineTitle);
    expect(banner).toHaveTextContent(S.en.offlinePaused);
    expect(screen.getByText("page body")).toBeInTheDocument();
    expect(screen.getByText("26,142.35")).toBeInTheDocument(); // the last data stays
    expect(screen.getByRole("status", { name: en["top.statusAria"] })).toHaveTextContent(/^as of /);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(en["guard.footerLead"]);
    await advance(1_000);
    expect(screen.getByText(/^Trying by itself in \d+ s$/)).toBeInTheDocument();

    const shellCalls = () => api.paths.filter((p) => p === "/api/runs/latest").length;
    const before = shellCalls();
    api.up = true;
    await advance(15_000);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(shellCalls()).toBe(before + 1); // the sidebar refetches once the API is back
    vi.useRealTimers();
  });

  it("tries again at once from the banner button", async () => {
    vi.useFakeTimers();
    const api = stubApi();
    api.up = false;
    renderShell();
    await advance(1_000);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    api.up = true;
    await act(async () => {
      screen.getByRole("button", { name: S.en.offlineAction }).click();
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    vi.useRealTimers();
  });

  it("forces the offline banner with ?state=offline and translates it to Hindi", async () => {
    stubApi();
    renderShell("/?state=offline");
    expect(screen.getByRole("alert")).toHaveTextContent(S.en.offlineTitle);
    await userEvent.click(screen.getByRole("button", { name: "हिं" }));
    expect(screen.getByRole("alert")).toHaveTextContent(S.hi.offlineTitle);
    expect(screen.getByRole("alert")).toHaveTextContent(S.hi.offlineWorks);
    expect(screen.getByRole("button", { name: S.hi.offlineAction })).toBeInTheDocument();
  });

  it("forces stale and closed words in the top bar", async () => {
    stubApi();
    const { unmount } = renderShell("/?state=stale");
    expect(await screen.findByText(new RegExp(`^${en["top.old"]}`))).toBeInTheDocument();
    unmount();
    renderShell("/?state=closed");
    await waitFor(() => {
      expect(screen.getByRole("status", { name: en["top.statusAria"] })).toHaveTextContent(en["top.closed"]);
    });
    expect(screen.queryByText(new RegExp(`^${en["top.old"]}`))).not.toBeInTheDocument();
  });
});
