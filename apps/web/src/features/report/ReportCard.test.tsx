import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/report";
import { saveConsent } from "@/lib/consent";
import { RUN, jsonResponse, mockFetch } from "@/test/fixtures";
import { CALIBRATION, HDFC, INFY, README, SUMMARY, TCS, row } from "./components/__fixtures__/report";

const S = strings.en;
const PAGE1 = "/api/ledger?run=latest&limit=8&offset=0";
const PAGE2 = "/api/ledger?run=latest&limit=8&offset=8";
const markdown = () => new Response(README, { status: 200, headers: { "Content-Type": "text/markdown" } });
const ROUTES = {
  "/api/ledger/summary": () => jsonResponse(SUMMARY),
  [PAGE1]: () => jsonResponse({ rows: [HDFC, TCS, INFY], total: 40 }),
  [PAGE2]: () => jsonResponse({ rows: [row({ id: "F-0289", name: "Asian Paints", ticker: "ASIANPAINT" })], total: 40 }),
  "/api/calibration/backtest": () => jsonResponse(CALIBRATION),
  "/api/runs/latest": () => jsonResponse({ ...RUN, committed_at: "2026-12-09T15:30:00+05:30" }),
  "/api/export/readme": markdown,
};

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search}</output>;
}

function renderAt(path = "/report-card", routes: Parameters<typeof mockFetch>[0] = ROUTES, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang);
  const fetch = mockFetch(routes);
  render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return fetch;
}

/** The first render also loads the lazy page chunk. */
const heading = () => screen.findByRole("heading", { name: S.title }, { timeout: 10_000 });
const ledgerReady = () => screen.findByRole("link", { name: "Open HDFC Bank research" });

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear(); // useApi keeps the last good answer there
});

// Every test renders the whole app with a lazy page chunk; under coverage and parallel files that can pass 5 s.
describe("ReportCard", { timeout: 20_000 }, () => {
  it("shows the summary, the ledger, the backtest card and the README preview from the API", async () => {
    renderAt();
    await heading();
    await ledgerReady();
    expect(await screen.findByText("52.4")).toBeInTheDocument();
    expect(screen.getByTestId("tile-revised")).toHaveTextContent("4");
    expect(
      screen.getByText(/Report card · run #7 · saved 9 Dec 2026, 15:30 IST · looks 4 weeks ahead/),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("54 out of 100, was 62, down 8")).toBeInTheDocument();
    expect(await screen.findByTestId("brier")).toHaveTextContent("0.259");
    expect(screen.getByText("BACKTEST")).toBeInTheDocument();
    expect(await screen.findByText(README.split("\n")[0])).toBeInTheDocument();
    expect(screen.getByText(/Live score starts 6 Jan 2027/)).toBeInTheDocument();
  });

  it("points the callout at the first row's first chance, then follows the row under the pointer", async () => {
    renderAt();
    await ledgerReady();
    expect(await screen.findByTestId("cal-callout")).toHaveTextContent("said 60–65");
    fireEvent.mouseEnter(
      screen.getByRole("link", { name: "Open Tata Consultancy Services research" }).closest("tr") as HTMLElement,
    );
    await waitFor(() => {
      expect(screen.getByTestId("cal-callout")).toHaveTextContent("said 45–50");
    });
  });

  it("pages with ?page= and asks the API for the next eight", async () => {
    const fetch = renderAt();
    await ledgerReady();
    await userEvent.click(screen.getByRole("button", { name: "Next 8" }));
    expect(await screen.findByRole("link", { name: "Open Asian Paints research" })).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("/report-card?page=2");
    expect(screen.getByText("2 of 5")).toBeInTheDocument();
    expect(fetch.mock.calls.some(([u]) => typeof u === "string" && u.endsWith(PAGE2))).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Previous 8" }));
    await ledgerReady();
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/report-card$/);
  });

  it("opens a row's research verdict", async () => {
    renderAt();
    await userEvent.click(await ledgerReady());
    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("/research/HDFCBANK?tab=verdict");
    });
  });

  it("copies the full README block and confirms with a toast", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    renderAt();
    await screen.findByText(README.split("\n")[0]);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await userEvent.click(screen.getByRole("button", { name: S.copyReadme }));
    expect(writeText).toHaveBeenCalledWith(README);
    expect(await screen.findByText(S.copied)).toBeInTheDocument();
  });

  it("selects the preview and says how to copy when the clipboard is blocked", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("denied"));
    renderAt();
    await screen.findByText(README.split("\n")[0]);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await userEvent.click(screen.getByRole("button", { name: S.copy }));
    expect(await screen.findByText(S.copyBlocked)).toBeInTheDocument();
    expect(window.getSelection()?.toString()).toContain("HDFCBANK");
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => {
      expect(screen.queryByText(S.copyBlocked)).not.toBeInTheDocument();
    });
  });

  it("before any run: tiles read 0, the table becomes the empty card, the backtest still shows", async () => {
    renderAt("/report-card", {
      ...ROUTES,
      "/api/ledger/summary": () => jsonResponse({ detail: "No run yet.", code: "no_run_yet" }, 404),
      [PAGE1]: () => jsonResponse({ rows: [], total: 0 }),
      "/api/runs/latest": () => jsonResponse({ detail: "No run yet.", code: "no_run_yet" }, 404),
    });
    expect(await screen.findByText(S.emptyTitle, {}, { timeout: 10_000 })).toBeInTheDocument();
    expect(screen.getByTestId("tile-open")).toHaveTextContent("0");
    expect(screen.getByTestId("tile-average")).toHaveTextContent("n/a");
    expect(screen.getByText(/^Report card$/, { selector: "p.eyebrow" })).toBeInTheDocument();
    expect(await screen.findByTestId("brier")).toBeInTheDocument();
  });

  it("keeps the backtest and exports working when the ledger fails, and retries", async () => {
    let fail = true;
    renderAt("/report-card", {
      ...ROUTES,
      [PAGE1]: () =>
        fail ? jsonResponse({ detail: "Bad", code: "bad_request" }, 400) : jsonResponse({ rows: [INFY], total: 1 }),
    });
    expect(await screen.findByText(S.ledgerError, {}, { timeout: 10_000 })).toBeInTheDocument();
    expect(await screen.findByTestId("brier")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download forecasts.csv" })).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: S.tryAgain }));
    expect(await screen.findByRole("link", { name: "Open Infosys research" })).toBeInTheDocument();
  });

  it("says the backtest has not run yet instead of showing numbers", async () => {
    renderAt("/report-card", {
      ...ROUTES,
      "/api/calibration/backtest": () => jsonResponse({ detail: "No backtest.", code: "no_backtest" }, 404),
    });
    expect(await screen.findByText(S.notRun, {}, { timeout: 10_000 })).toBeInTheDocument();
    expect(screen.queryByTestId("brier")).not.toBeInTheDocument();
  });

  it("offers Try again when the backtest request fails", async () => {
    renderAt("/report-card", {
      ...ROUTES,
      "/api/calibration/backtest": () => jsonResponse({ detail: "Bad", code: "bad_request" }, 400),
    });
    await screen.findByText(S.calError, {}, { timeout: 10_000 });
    const card = screen.getByRole("region", { name: S.calTitle });
    expect(within(card).getByRole("button", { name: S.tryAgain })).toBeInTheDocument();
  });

  it("renders in Hindi", async () => {
    renderAt("/report-card", ROUTES, "hi");
    expect(await screen.findByRole("heading", { name: strings.hi.title }, { timeout: 10_000 })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "HDFC Bank की रिसर्च खोलें" })).toBeInTheDocument();
  });
});
