import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import { LangProvider } from "@/i18n";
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
    expect(await screen.findByText(en["top.old"])).toBeInTheDocument();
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
    ["/welcome", ""],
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
