import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import en from "../../i18n/en";
import hi from "../../i18n/hi";
import { LangProvider } from "../../i18n";
import { MARKET_STRIP, jsonResponse, mockFetch } from "../../test/fixtures";
import AppShell from "./AppShell";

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

  it("marks the active nav section from the path", () => {
    mockFetch({});
    renderShell("/research/TCS");
    expect(document.body.dataset.active).toBe("research");
  });

  it("switches the chrome to Hindi from the top bar", async () => {
    mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
    renderShell();
    await userEvent.click(screen.getByRole("button", { name: "हिं" }));
    await waitFor(() => {
      expect(screen.getByRole("link", { name: hi["nav.home"] })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "हिं" })).toHaveAttribute("aria-pressed", "true");
  });
});
