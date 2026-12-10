import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import strings from "@/i18n/strings/portfolio";
import { saveConsent } from "@/lib/consent";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { Portfolio } from "@/types";
import { BACKTEST, BOOK, LIMITS, QUEUED } from "./components/__fixtures__/portfolio";
import { BACKTEST_PATH, FORECASTS_PATH, PORTFOLIO_PATH } from "./components/paths";

const S = strings.en;
const H = strings.hi;
const FORECASTS = {
  run: null,
  forecasts: [
    { ticker: "RELIANCE", change_pct: 0.9 },
    { ticker: "ICICIBANK", change_pct: -0.2 },
    { ticker: "TCS", change_pct: 0 },
  ],
};
const ROUTES = {
  [PORTFOLIO_PATH]: () => jsonResponse(BOOK),
  [BACKTEST_PATH]: () => jsonResponse(BACKTEST),
  [FORECASTS_PATH]: () => jsonResponse(FORECASTS),
};

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname}</output>;
}

function renderAt(routes: Parameters<typeof mockFetch>[0] = ROUTES, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang);
  const fetch = mockFetch(routes);
  render(
    <LangProvider>
      <MemoryRouter initialEntries={["/portfolio"]}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return fetch;
}

const withBook = (patch: Partial<Portfolio>) => ({
  ...ROUTES,
  [PORTFOLIO_PATH]: () => jsonResponse({ ...BOOK, ...patch }),
});
/** The first render also loads the lazy page chunk. */
const heading = (name: string = en["page.portfolio"]) =>
  screen.findByRole("heading", { level: 1, name }, { timeout: 10_000 });
const live = () => screen.findByRole("region", { name: S.liveTitle });
const backtestPanel = () => screen.getByRole("region", { name: S.btTitle });

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear(); // useApi keeps the last good answer there
});

describe("Portfolio", { timeout: 20_000 }, () => {
  it("marks the sidebar item and the Overview tab as current", async () => {
    renderAt();
    await heading();
    const tabs = screen.getByRole("navigation", { name: S.tabsAria });
    expect(within(tabs).getByRole("link", { name: S.tabOverview })).toHaveAttribute("aria-current", "page");
    expect(within(tabs).getByRole("link", { name: S.tabWhatIf })).not.toHaveAttribute("aria-current");
    expect(document.querySelector('[data-nav="portfolio"]')).toHaveAttribute("aria-current", "page");
  });

  it("shows the live value in Indian grouping, the day and the start, and no Sharpe before 20 days", async () => {
    renderAt();
    const panel = await live();
    expect(await within(panel).findByText("₹10,01,240")).toBeInTheDocument();
    expect(within(panel).getByText("Day 1 · started 9 Dec 2026")).toBeInTheDocument();
    expect(within(panel).getByText("Started with ₹10,00,000 of practice money.")).toBeInTheDocument();
    expect(within(panel).getByText(S.sharpeNeeds)).toBeInTheDocument();
    expect(within(panel).getByText("1 of 20")).toBeInTheDocument();
    expect(within(panel).getByText("we are 0.30 pts behind", { exact: false })).toBeInTheDocument();
    expect(within(panel).getByText("· ₹1,80,223")).toBeInTheDocument();
    // LIVE and BACKTEST never mix: the backtest Sharpe and CAGR stay out of the live card.
    expect(within(panel).queryByText("1.18")).toBeNull();
    expect(within(panel).queryByText("14.2%")).toBeNull();
    expect(within(panel).queryByText("BACKTEST")).toBeNull();
  });

  it("shows a live Sharpe with two decimals once the API has one, and the ahead/level wording", async () => {
    renderAt(withBook({ sharpe: 0.9234, sharpe_ready_in_days: 0, change_pct: 0.5, nifty_change_pct: 0.2 }));
    const panel = await live();
    expect(await within(panel).findByText("0.92")).toBeInTheDocument();
    expect(within(panel).queryByText(S.sharpeNeeds)).toBeNull();
    expect(within(panel).getByText("we are 0.30 pts ahead", { exact: false })).toBeInTheDocument();
  });

  it("says when the book is level with NIFTY and down from the start", async () => {
    renderAt(withBook({ value: 990_000, change_pct: -1, nifty_change_pct: -1 }));
    const panel = await live();
    expect(await within(panel).findByText(`· ${S.level}`)).toBeInTheDocument();
    expect(within(panel).getByText("down ₹10,000")).toBeInTheDocument();
  });

  it("puts four backtest numbers and the caveat in the dashed BACKTEST panel", async () => {
    renderAt();
    await heading();
    const panel = backtestPanel();
    expect(panel.className).toContain("border-dashed");
    expect(await within(panel).findByText("14.2%")).toBeInTheDocument();
    expect(within(panel).getByText("1.18")).toBeInTheDocument();
    expect(within(panel).getByText("−7.2%")).toBeInTheDocument();
    expect(within(panel).getByText("−4.1%")).toBeInTheDocument();
    expect(within(panel).getByText("worst of 34 months")).toBeInTheDocument();
    expect(within(panel).getByText("Jan 2024 – Oct 2026 · not live results")).toBeInTheDocument();
    expect(within(panel).getByText(BACKTEST.caveat.en)).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: /BACKTEST/ })).toHaveAttribute("href", "/report-card");
  });

  it("says the backtest has not run yet when the API has no file", async () => {
    renderAt({ ...ROUTES, [BACKTEST_PATH]: () => jsonResponse({ detail: "x", code: "no_backtest" }, 404) });
    await heading();
    expect(await within(backtestPanel()).findByText(S.btMissing)).toBeInTheDocument();
    expect(within(backtestPanel()).queryByText("1.18")).toBeNull();
    const chart = screen.getByRole("region", { name: S.chartTitle });
    expect(within(chart).getByText(S.btMissing)).toBeInTheDocument();
  });

  it("offers Try again when the backtest fails, and the live side still renders", async () => {
    let calls = 0;
    renderAt({
      ...ROUTES,
      [BACKTEST_PATH]: () => {
        calls += 1;
        return calls === 1 ? jsonResponse({ detail: "boom", code: "internal" }, 500) : jsonResponse(BACKTEST);
      },
    });
    const retry = await within(backtestPanel()).findByRole("button", { name: S.tryAgain }, { timeout: 10_000 });
    expect(within(backtestPanel()).getByText(S.btError)).toBeInTheDocument();
    expect(await within(await live()).findByText("₹10,01,240")).toBeInTheDocument();
    await userEvent.click(retry);
    expect(await within(backtestPanel()).findByText("1.18")).toBeInTheDocument();
  });

  it("draws three meters with full-sentence labels, a limit mark and the word state from the API", async () => {
    renderAt();
    await heading();
    const limits = await screen.findByRole("region", { name: S.limitsTitle });
    const meters = within(limits).getAllByRole("img");
    expect(meters.map((m) => m.getAttribute("aria-label"))).toEqual([
      "Largest single stock: 9.2 percent used of a 10 percent limit, close to limit",
      "Biggest sector: 26.7 percent used of a 30 percent limit, ok",
      "Dip from the highest point: 0.0 percent dip, the stop is at minus 8 percent, ok",
    ]);
    expect(within(limits).getByText("Close to limit")).toBeInTheDocument();
    expect(within(limits).getAllByText("OK")).toHaveLength(2);
    expect(within(limits).getByText("of 10% limit · Reliance")).toBeInTheDocument();
    expect(within(limits).getByText("of −8% stop · day 1")).toBeInTheDocument();
    expect(meters[0].querySelector("span")?.getAttribute("style")).toContain("76.6");
  });

  it("shows the over-the-limit line and the stop banner when the API says so", async () => {
    renderAt(
      withBook({
        limits: [
          { ...LIMITS[0], current: 10.4, state: "breach" },
          LIMITS[1],
          { ...LIMITS[2], current: -8.1, state: "breach" },
        ],
      }),
    );
    await heading();
    expect(await screen.findByText(S.breachLine)).toBeInTheDocument();
    expect(screen.getByText(S.stopBanner)).toBeInTheDocument();
    expect(screen.getAllByText("Over the limit")).toHaveLength(2);
  });

  it("lists holdings largest first in a real table, folds the rest, and adds up to 100% with cash", async () => {
    renderAt();
    await heading();
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row");
    // header + 9 holdings + "6 smaller holdings" + cash
    expect(rows).toHaveLength(12);
    expect(within(rows[1]).getByRole("link", { name: "Open Reliance research" })).toHaveAttribute(
      "href",
      "/research/RELIANCE",
    );
    expect(within(rows[1]).getByText(S.largest)).toBeInTheDocument();
    expect(within(rows[1]).getByText("+0.9%")).toBeInTheDocument();
    expect(within(table).getByText("−0.2%")).toBeInTheDocument();
    expect(within(table).getByText("6 smaller holdings")).toBeInTheDocument();
    expect(within(table).getByText("44 to 56")).toBeInTheDocument();
    expect(within(table).getByText("18.0%")).toBeInTheDocument();
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((c) => c.textContent),
    ).toEqual([S.colStock, S.colSector, S.colShare, S.colChance, S.colToday]);
    const weights = within(table)
      .getAllByText(/^\d+\.\d%$/)
      .map((el) => Number(el.textContent.replace("%", "")));
    // nine holdings + the folded row + cash = the whole book
    expect(weights.reduce((a, b) => a + b, 0)).toBeCloseTo(100, 1);
  });

  it("expands to every holding in place and opens a stock's research from its row", async () => {
    renderAt();
    await heading();
    const toggle = await screen.findByRole("button", { name: "Show all 15" });
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(17);
    expect(screen.queryByText("6 smaller holdings")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: S.showFewer }));
    expect(screen.getByText("6 smaller holdings")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show all 15" }));
    await userEvent.click(screen.getByRole("link", { name: "Open HUL research" }));
    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("/research/HINDUNILVR");
    });
  });

  it("shows n/a in Today when the forecasts cannot load", async () => {
    renderAt({ [PORTFOLIO_PATH]: ROUTES[PORTFOLIO_PATH], [BACKTEST_PATH]: ROUTES[BACKTEST_PATH] });
    await heading();
    expect((await screen.findAllByText(S.notAvailable)).length).toBeGreaterThan(0);
  });

  it("labels the chart's lowest point with the same figure as the Biggest dip tile, and draws the stop line", async () => {
    renderAt();
    await heading();
    const chart = screen.getByRole("region", { name: S.chartTitle });
    const img = await within(chart).findByRole("img");
    expect(img.getAttribute("aria-label")).toBe(
      "Backtest dips from the highest point, Jan 2024 to Oct 2026. The lowest point was −7.2% on 4 Mar 2025. The stop line is at −8%.",
    );
    expect(within(chart).getByText("Lowest: −7.2%")).toBeInTheDocument();
    expect(within(chart).getByText("Stop line −8%")).toBeInTheDocument();
    expect(within(backtestPanel()).getByText("−7.2%")).toBeInTheDocument();
    expect(within(chart).getByText("The rules stayed 0.8 pts inside the stop line.")).toBeInTheDocument();
  });

  it("counts stop hits when the backtest crossed the stop", async () => {
    const deep = {
      ...BACKTEST,
      max_drawdown_pct: -9,
      drawdown: [
        { date: "2024-01-01", pct: 0 },
        { date: "2024-02-01", pct: -9 },
      ],
    };
    renderAt({ ...ROUTES, [BACKTEST_PATH]: () => jsonResponse(deep) });
    await heading();
    expect(await screen.findByText("The stop was hit 1 times in the backtest.")).toBeInTheDocument();
  });

  it("replaces the live side with an error card and Try again when the portfolio API is down", async () => {
    let calls = 0;
    renderAt({
      ...ROUTES,
      [PORTFOLIO_PATH]: () => {
        calls += 1;
        return calls === 1 ? jsonResponse({ detail: "down", code: "internal" }, 500) : jsonResponse(BOOK);
      },
    });
    const alert = await screen.findByRole("alert", {}, { timeout: 10_000 });
    expect(within(alert).getByText(S.bookError)).toBeInTheDocument();
    expect(await within(backtestPanel()).findByText("1.18")).toBeInTheDocument();
    await userEvent.click(within(alert).getByRole("button", { name: S.tryAgain }));
    expect(await within(await live()).findByText("₹10,01,240")).toBeInTheDocument();
  });

  it("waits for the first run when there is no book yet", async () => {
    renderAt(withBook({ day: 0, started_on: "", holdings: [], sectors: [], value: 1_000_000, cash_pct: 100 }));
    const panel = await live();
    expect(await within(panel).findByText(`· ${S.waiting}`)).toBeInTheDocument();
    expect(screen.getByText(S.holdEmpty)).toBeInTheDocument();
  });

  it("shows queued paper trades under the holdings title, even before anything has filled", async () => {
    renderAt(withBook({ holdings: [], sectors: [], cash_pct: 100, queued: QUEUED }));
    const table = await screen.findByRole("region", { name: S.holdTitle }, { timeout: 10_000 });
    expect(
      within(table).getByText("3 practice changes waiting · the next ones fill at the close on 10 Dec"),
    ).toBeInTheDocument();
    expect(screen.queryByText(S.holdEmpty)).toBeNull();
    await userEvent.click(within(table).getByRole("button", { name: S.queuedShow }));
    expect(within(table).getAllByRole("listitem")).toHaveLength(3);
    expect(within(table).getByRole("cell", { name: "100.0%" })).toBeInTheDocument(); // all cash until the close
  });

  it("switches every label to Hindi and keeps Latin digits", async () => {
    renderAt(ROUTES, "hi");
    await heading(hi["page.portfolio"]);
    const panel = await screen.findByRole("region", { name: H.liveTitle });
    expect(await within(panel).findByText("₹10,01,240")).toBeInTheDocument();
    expect(within(panel).getByText("दिन 1 · 9 दिसंबर 2026 को शुरू")).toBeInTheDocument();
    expect(screen.getByText(H.sharpeNeeds)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: H.btTitle })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: H.limitsTitle })).toBeInTheDocument();
    expect(screen.getByText(H.holdTitle)).toBeInTheDocument();
    expect(screen.getByText("सीमा के पास")).toBeInTheDocument();
    expect(screen.queryByText(en["page.portfolio"])).toBeNull();
  });

  it("never says buy, sell or a promised return", async () => {
    renderAt();
    await heading();
    await screen.findByText("1.18");
    expect(document.body.textContent).not.toMatch(/\b(buy|sell|profit|you should)\b/i);
  });
});
