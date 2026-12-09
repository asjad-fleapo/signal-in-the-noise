import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import { lastTicker } from "@/lib/lastTicker";
import { mockFetch } from "@/test/fixtures";
import AppRoutes from "./routes";

function renderAt(path: string) {
  mockFetch({}); // shell data calls 404: the routes must still render
  return render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </LangProvider>,
  );
}

const heading = () => screen.getByRole("heading", { level: 1 });

describe("AppRoutes", () => {
  it.each([
    ["/", en["page.home"]],
    ["/welcome", en["page.welcome"]],
    ["/research/TCS", en["page.research"]],
    ["/sources/S1", en["page.source"]],
    ["/report-card", en["page.report"]],
    ["/news", en["page.news"]],
    ["/shock", en["page.shock"]],
    ["/shock/sh-1", en["page.shock"]],
    ["/portfolio", en["page.portfolio"]],
    ["/portfolio/what-if", en["page.whatIf"]],
    ["/explain/TCS", en["page.explain"]],
    ["/behind", en["page.behind"]],
    ["/kit", en["page.kit"]], // dev-only route; Vitest runs in dev mode
  ])("renders %s inside the shell", (path, title) => {
    renderAt(path);
    expect(heading()).toHaveTextContent(title);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(en["guard.footerLead"]);
  });

  it("shows the not-found screen for an unknown path", () => {
    renderAt("/no-such-page");
    expect(heading()).toHaveTextContent(en["page.notFound"]);
    expect(screen.getByRole("link", { name: en["page.goHome"] })).toHaveAttribute("href", "/");
  });

  it.each([
    ["/research", en["page.research"]],
    ["/explain", en["page.explain"]],
  ])("redirects bare %s to the default ticker", (path, title) => {
    renderAt(path);
    expect(heading()).toHaveTextContent(title);
    expect(screen.getByText("HDFCBANK")).toBeInTheDocument();
  });

  it("remembers the opened ticker so the nav links follow it", async () => {
    renderAt("/explain/tcs");
    expect(lastTicker()).toBe("TCS");
    const nav = screen.getByRole("navigation", { name: en["nav.aria"] });
    await waitFor(() => {
      expect(within(nav).getByRole("link", { name: en["nav.explain"] })).toHaveAttribute("href", "/explain/TCS");
    });
  });

  it("labels a screen without params by its design frame", () => {
    renderAt("/report-card");
    expect(screen.getByText("Frame 07-report-card")).toBeInTheDocument();
  });
});
