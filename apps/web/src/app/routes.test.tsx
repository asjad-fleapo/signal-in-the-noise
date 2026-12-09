import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import onboarding from "@/i18n/strings/onboarding";
import stateStrings from "@/i18n/strings/state";
import { saveConsent } from "@/lib/consent";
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

const heading = () => screen.findByRole("heading", { level: 1 });
const navLink = (label: string) =>
  within(screen.getByRole("navigation", { name: en["nav.aria"] })).getByRole("link", { name: label });

describe("AppRoutes", () => {
  beforeEach(() => {
    saveConsent("en"); // past the first-run card (spec 01); the gate itself is tested in AppShell.test.tsx
  });

  it("shows a loading skeleton in <main> while a page chunk loads", () => {
    // First test in the file, so this chunk has not been loaded yet.
    renderAt("/report-card");
    const main = screen.getByRole("main");
    expect(main.querySelector(".sk")).not.toBeNull();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
  });

  it.each([
    ["/", en["page.home"]],
    ["/welcome?reset=1", onboarding.en.title],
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
    ["/states", stateStrings.en.sheetTitle], // dev-only reference sheet
    ["/no-such-page", en["page.notFound"]],
  ])("renders %s from its own page module inside the shell", async (path, title) => {
    renderAt(path);
    expect(await heading()).toHaveTextContent(title);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(en["guard.footerLead"]);
  });

  it("draws all six states on the /states sheet from the real StateCard", async () => {
    renderAt("/states");
    await heading();
    const kinds = [...document.querySelectorAll("section[data-kind]")].map((el) => el.getAttribute("data-kind"));
    expect(kinds).toEqual(["empty", "loading", "error", "stale", "closed", "offline"]);
    expect(screen.getByText(stateStrings.en.emptyTitle)).toBeInTheDocument();
    expect(screen.getByText(stateStrings.en.offlineTitle)).toBeInTheDocument();
    // The sheet is a reference: no panel steals focus.
    expect(document.activeElement).toBe(document.body);
  });

  it.each(["empty", "loading", "error", "stale", "closed", "offline"])(
    "keeps the page and the footer with ?state=%s",
    async (state) => {
      renderAt(`/?state=${state}`);
      expect(await heading()).toHaveTextContent(en["page.home"]);
      expect(screen.getByRole("contentinfo")).toHaveTextContent(en["guard.footer"]);
    },
  );

  it("links the not-found screen back to Home", async () => {
    renderAt("/no-such-page");
    expect(await heading()).toHaveTextContent(en["page.notFound"]);
    expect(screen.getByRole("link", { name: en["page.goHome"] })).toHaveAttribute("href", "/");
  });

  it.each([
    ["/research", en["page.research"]],
    ["/explain", en["page.explain"]],
  ])("redirects bare %s to the default ticker", async (path, title) => {
    renderAt(path);
    expect(await heading()).toHaveTextContent(title);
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
    expect(await heading()).toHaveTextContent(en["page.news"]);
    expect(navLink(en["nav.explain"])).toHaveAttribute("href", "/explain/INFY");
    expect(navLink(en["nav.research"])).toHaveAttribute("href", "/research/INFY");
  });

  it("labels a screen without params by its design frame", async () => {
    renderAt("/report-card");
    expect(await screen.findByText("Frame 07-report-card")).toBeInTheDocument();
  });

  it.each([
    ["/shock", "10-shock-idle"],
    ["/shock/sh-1", "11-shock-checking"],
  ])("points %s at its design frame", async (path, frame) => {
    renderAt(path);
    expect(await screen.findByText(new RegExp(`screens/${frame}\\.html`))).toBeInTheDocument();
  });
});
