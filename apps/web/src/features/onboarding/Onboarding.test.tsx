import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppShell from "@/components/shell/AppShell";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import S from "@/i18n/strings/onboarding";
import { CONSENT_KEY, browserWantsHindi, clearConsent, hasConsent, saveConsent } from "@/lib/consent";
import { MARKET_STRIP, jsonResponse, mockFetch } from "@/test/fixtures";
import Onboarding from "./Onboarding";

/** Shows where the router is, outside the shell, so redirects can be checked. */
function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{pathname + search}</output>;
}

function renderApp(path: string) {
  const fetch = mockFetch({ "/api/market": () => jsonResponse(MARKET_STRIP) });
  const view = render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="welcome" element={<Onboarding />} />
            <Route path="*" element={<p>page body 26,142.35</p>} />
          </Route>
        </Routes>
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return { fetch, ...view };
}

const where = () => screen.getByTestId("where").textContent;
const dialog = () => screen.getByRole("dialog", { name: S.en.title });
const ack = () => screen.getByRole("checkbox", { name: S.en.ack });
const startButton = () => screen.getByRole("button", { name: S.en.start });

afterEach(() => {
  clearConsent();
  vi.restoreAllMocks();
});

describe("consent gate (spec 01)", () => {
  it.each(["/", "/research/HDFCBANK", "/portfolio"])(
    "shows the card over an inert, data-free shell on %s in a fresh profile",
    async (path) => {
      const { fetch } = renderApp(path);
      expect(where()).toBe(`/welcome?next=${encodeURIComponent(path)}`);
      expect(dialog()).toBeInTheDocument();
      expect(screen.getByTestId("locked-shell")).toHaveAttribute("inert");
      expect(screen.queryByText(/page body/)).not.toBeInTheDocument();
      expect(screen.queryByText(/\d{1,3}(,\d{2,3})+\.\d+/)).not.toBeInTheDocument(); // no price-like number
      await act(async () => {
        await new Promise((r) => setTimeout(r, 20));
      });
      expect(fetch).not.toHaveBeenCalled();
    },
  );

  it("keeps the shell's footer disclosure and labels under the scrim", () => {
    renderApp("/");
    const shell = screen.getByTestId("locked-shell");
    expect(within(shell).getByText(en["guard.footer"])).toBeInTheDocument();
    expect(within(shell).getByText(en["nav.home"])).toBeInTheDocument();
    expect(within(shell).queryAllByRole("link", { hidden: true })).toEqual([]);
  });

  it("enables the button only once the box is ticked, by mouse", async () => {
    renderApp("/");
    expect(startButton()).toBeDisabled();
    await userEvent.click(screen.getByText(S.en.ack));
    expect(ack()).toBeChecked();
    expect(startButton()).toBeEnabled();
    await userEvent.click(ack());
    expect(startButton()).toBeDisabled();
  });

  it("ticks the box with Space", async () => {
    renderApp("/");
    ack().focus();
    await userEvent.keyboard(" ");
    expect(ack()).toBeChecked();
    expect(startButton()).toBeEnabled();
  });

  it("switches the card and the shell to Hindi without losing the tick", async () => {
    renderApp("/");
    await userEvent.click(ack());
    await userEvent.click(screen.getByRole("button", { name: S.hi.langHi }));
    const card = screen.getByRole("dialog", { name: S.hi.title });
    expect(within(card).getByRole("button", { name: S.hi.langHi })).toHaveAttribute("aria-pressed", "true");
    expect(within(card).getByRole("checkbox", { name: S.hi.ack })).toBeChecked();
    expect(within(card).getByText(S.hi.promiseTitle)).toBeInTheDocument();
    expect(within(screen.getByTestId("locked-shell")).getByText(hi["nav.home"])).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("hi");
    expect(localStorage.getItem("dost.lang")).toBe("hi");
  });

  it("stores consent and lands on the page first asked for, with its query", async () => {
    const { fetch } = renderApp("/research/HDFCBANK?tab=verdict");
    await userEvent.click(screen.getByRole("button", { name: S.en.langHi }));
    await userEvent.click(screen.getByRole("checkbox", { name: S.hi.ack }));
    await userEvent.click(screen.getByRole("button", { name: S.hi.start }));

    const record = JSON.parse(localStorage.getItem(CONSENT_KEY) ?? "{}") as Record<string, unknown>;
    expect(record).toMatchObject({ v: 1, lang: "hi" });
    expect(record.accepted_at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+05:30$/);
    expect(where()).toBe("/research/HDFCBANK?tab=verdict");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(/page body/)).toBeInTheDocument();
    expect(await screen.findByText("26,142.35")).toBeInTheDocument(); // the shell starts fetching only now
    expect(fetch).toHaveBeenCalled();
  });

  it("goes home when next is missing or points off-site", async () => {
    renderApp("/welcome?next=%2F%2Fevil.example");
    await userEvent.click(ack());
    await userEvent.click(startButton());
    expect(where()).toBe("/");
  });

  it("goes straight in on a return visit, and /welcome sends a consented user home", () => {
    saveConsent("en");
    const { unmount } = renderApp("/portfolio");
    expect(where()).toBe("/portfolio");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    unmount();
    renderApp("/welcome");
    expect(where()).toBe("/");
  });

  it("shows the card again with /welcome?reset=1 and clears only consent", () => {
    saveConsent("en");
    localStorage.setItem("dost.lang", "en");
    renderApp("/welcome?reset=1");
    expect(dialog()).toBeInTheDocument();
    expect(hasConsent()).toBe(false);
    expect(localStorage.getItem("dost.lang")).toBe("en");
  });

  it("ignores Escape and clicks on the scrim", async () => {
    renderApp("/");
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByTestId("scrim"));
    expect(dialog()).toBeInTheDocument();
    expect(where()).toBe("/welcome?next=%2F");
  });

  it("starts focus on the title and keeps Tab inside the card", async () => {
    renderApp("/");
    const title = screen.getByRole("heading", { level: 1, name: S.en.title });
    expect(document.activeElement).toBe(title);
    await userEvent.click(ack());
    title.focus();
    const enBtn = screen.getByRole("button", { name: S.en.langEn });
    const hiBtn = screen.getByRole("button", { name: S.en.langHi });
    for (const want of [enBtn, hiBtn, ack(), startButton(), enBtn, hiBtn]) {
      await userEvent.tab();
      expect(document.activeElement).toBe(want);
    }
  });

  it("names the dialog and lists all four disclosures", () => {
    renderApp("/");
    expect(dialog()).toHaveAttribute("aria-modal", "true");
    for (const key of ["promise1Bold", "promise2Bold", "promise3Bold", "promise4Bold"] as const) {
      expect(within(dialog()).getByText(S.en[key])).toBeInTheDocument();
    }
    expect(within(dialog()).getByText(S.en.smallPrint)).toBeInTheDocument();
  });

  it("warns when consent cannot be saved, and still lets the user in for this session", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "QuotaExceededError");
    });
    renderApp("/news");
    expect(within(dialog()).getByText(S.en.smallPrintUnsaved)).toBeInTheDocument();
    await userEvent.click(ack());
    await userEvent.click(startButton());
    expect(where()).toBe("/news");
    expect(hasConsent()).toBe(true);
  });
});

describe("first language", () => {
  function setBrowserLanguage(lang: string) {
    vi.spyOn(navigator, "language", "get").mockReturnValue(lang);
  }

  it("starts in Hindi for a Hindi browser with no saved language", () => {
    setBrowserLanguage("hi-IN");
    expect(browserWantsHindi()).toBe(true);
    renderApp("/");
    expect(screen.getByRole("dialog", { name: S.hi.title })).toBeInTheDocument();
  });

  it("keeps a saved language over the browser's", () => {
    setBrowserLanguage("hi-IN");
    localStorage.setItem("dost.lang", "en");
    expect(browserWantsHindi()).toBe(false);
  });

  it("stays in English for other browsers", () => {
    setBrowserLanguage("en-IN");
    expect(browserWantsHindi()).toBe(false);
  });

  it("uses the browser language when storage is blocked", () => {
    setBrowserLanguage("hi");
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    expect(browserWantsHindi()).toBe(true);
  });
});
