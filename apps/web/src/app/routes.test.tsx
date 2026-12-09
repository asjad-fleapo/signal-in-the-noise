import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import { lastTicker } from "@/lib/lastTicker";
import { mockFetch } from "@/test/fixtures";
import AppRoutes from "./routes";

function renderRoutes(path: string) {
  return render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </LangProvider>,
  );
}

function renderAt(path: string) {
  mockFetch({}); // shell data calls 404: the routes must still render
  return renderRoutes(path);
}

const heading = () => screen.getByRole("heading", { level: 1 });
const navLink = (label: string) =>
  within(screen.getByRole("navigation", { name: en["nav.aria"] })).getByRole("link", { name: label });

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

  it("points the nav links at the opened ticker on the first render", () => {
    // Shell data requests never settle, so nothing else re-renders the sidebar after the screen mounts.
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => undefined)),
    );
    renderRoutes("/explain/tcs");
    expect(navLink(en["nav.explain"])).toHaveAttribute("href", "/explain/TCS");
    expect(navLink(en["nav.research"])).toHaveAttribute("href", "/research/TCS");
    expect(lastTicker()).toBe("TCS");
  });

  it("keeps the nav links on that ticker after leaving it", async () => {
    renderAt("/research/infy");
    await userEvent.click(navLink(en["nav.news"]));
    expect(heading()).toHaveTextContent(en["page.news"]);
    expect(navLink(en["nav.explain"])).toHaveAttribute("href", "/explain/INFY");
    expect(navLink(en["nav.research"])).toHaveAttribute("href", "/research/INFY");
  });

  it("labels a screen without params by its design frame", () => {
    renderAt("/report-card");
    expect(screen.getByText("Frame 07-report-card")).toBeInTheDocument();
  });
});
