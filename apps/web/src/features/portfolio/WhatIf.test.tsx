import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import hi from "@/i18n/hi";
import strings from "@/i18n/strings/portfolio";
import { saveConsent } from "@/lib/consent";
import { jsonResponse } from "@/test/fixtures";
import { BOOK, CUSTOM, LIMITS, STRESS } from "./components/__fixtures__/portfolio";
import { PORTFOLIO_PATH, STRESS_PATH } from "./components/paths";

const S = strings.en;
const H = strings.hi;
type Handler = (init?: RequestInit) => Response;

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search}</output>;
}

/** fetch stub that tells GET from POST on the same path; unknown paths are a 404 in the contract shape. */
function stubFetch(routes: Record<string, Handler>) {
  const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
    const key = `${init?.method ?? "GET"} ${url.pathname}${url.search}`;
    const route = routes[key] as Handler | undefined;
    return Promise.resolve(route ? route(init) : jsonResponse({ detail: "Not Found", code: "not_found" }, 404));
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const ROUTES: Record<string, Handler> = {
  [`GET ${STRESS_PATH}`]: () => jsonResponse(STRESS),
  [`GET ${PORTFOLIO_PATH}`]: () => jsonResponse(BOOK),
};

function renderAt(path = "/portfolio/what-if", routes = ROUTES, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang);
  const fetch = stubFetch(routes);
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

const heading = (name: string = en["page.whatIf"]) =>
  screen.findByRole("heading", { level: 1, name }, { timeout: 10_000 });
const cards = async () => within(await screen.findByRole("group", { name: S.cardsAria })).getAllByRole("button");
/** Body rows of a table, typed so their cells can be read. */
const bodyRows = (table: HTMLElement) => [...table.querySelectorAll<HTMLTableRowElement>("tbody tr")];
const detailTitle = () => screen.getByRole("heading", { level: 2, name: /here is what happens|what happens to/ });

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("WhatIf", { timeout: 20_000 }, () => {
  it("marks the What if tab and the sidebar item as current", async () => {
    renderAt();
    await heading();
    const tabs = screen.getByRole("navigation", { name: S.tabsAria });
    expect(within(tabs).getByRole("link", { name: S.tabWhatIf })).toHaveAttribute("aria-current", "page");
    expect(within(tabs).getByRole("link", { name: S.tabOverview })).not.toHaveAttribute("aria-current");
    expect(document.querySelector('[data-nav="portfolio"]')).toHaveAttribute("aria-current", "page");
  });

  it("shows four cards with a plain and a technical label, a signed move and a word state", async () => {
    renderAt();
    await heading();
    const [repo, nifty, it15, inr] = await cards();
    expect(within(repo).getByText(S.plain_repo_50)).toBeInTheDocument();
    expect(within(repo).getByText(S.tech_repo_50)).toBeInTheDocument();
    expect(within(repo).getByText("−3.1%")).toBeInTheDocument();
    expect(within(repo).getByText(S.stateInside)).toBeInTheDocument();
    expect(within(nifty).getByText("−8.4%")).toBeInTheDocument();
    expect(within(nifty).getByText("Crosses the −8% stop")).toBeInTheDocument();
    expect(within(it15).getByText("−2.9%")).toBeInTheDocument();
    expect(within(inr).getByText("+0.6%")).toBeInTheDocument();
    expect(within(inr).getByText(S.stateGain)).toBeInTheDocument();
    expect(
      screen.getByText("Stress tests on today’s practice book · ₹10,01,240 · 9 Dec 2026, 15:30"),
    ).toBeInTheDocument();
  });

  it("selects the card that crosses the stop on load and explains it in three steps", async () => {
    renderAt();
    await heading();
    const [repo, nifty] = await cards();
    expect(nifty).toHaveAttribute("aria-pressed", "true");
    expect(repo).toHaveAttribute("aria-pressed", "false");
    expect(within(nifty).getByText(S.showingBelow)).toBeInTheDocument();
    expect(detailTitle()).toHaveTextContent("If NIFTY 50 falls 10%, here is what happens to the practice book");
    expect(screen.getByText("about ₹84,100 of practice money")).toBeInTheDocument();
    expect(screen.getByText("Crosses the −8% stop by 0.4 pts")).toBeInTheDocument();
    const bar = screen.getByRole("img", { name: /Bar from 0 to −8.4%/ });
    expect(bar).toHaveAccessibleName("Bar from 0 to −8.4%. The stop line is at −8%. After the plan the fall is −6.9%.");
    expect(within(bar).getByText("Stop −8%")).toBeInTheDocument();
    expect(within(bar).getByText("before the plan −8.4%")).toBeInTheDocument();
    expect(within(bar).getByText("after the plan −6.9%")).toBeInTheDocument();
  });

  it("adds the hardest-hit rows, the other stocks and cash up to the whole-book number", async () => {
    renderAt();
    await heading();
    await cards();
    const table = screen.getAllByRole("table")[0];
    const rows = bodyRows(table);
    expect(rows.map((r) => r.cells[0].textContent)).toEqual([
      "SBI 5.0%",
      "Axis Bank 4.5%",
      "L&T 7.4%",
      "Other 12 stocks",
      "Cash 18%",
      S.wholeBook,
    ]);
    const costs = rows.slice(0, 5).map((r) => Number(r.cells[2].textContent.replace("−", "-")));
    expect(costs.reduce((a, b) => a + b, 0)).toBeCloseTo(-8.4, 2);
    expect(rows[5].cells[2]).toHaveTextContent("−8.40 pts");
    expect(within(table).getByRole("link", { name: "SBI" })).toHaveAttribute("href", "/research/SBIN");
  });

  it("lists the plan before and after for each trimmed position and cash, summing to 100%", async () => {
    renderAt();
    await heading();
    await cards();
    const plan = screen.getByRole("region", { name: S.planTitle });
    const rows = bodyRows(plan);
    expect(rows.map((r) => r.cells[0].textContent)).toEqual([
      "SBI",
      "Axis Bank",
      "L&T",
      "ICICI Bank",
      "Reliance",
      "Cash",
    ]);
    expect(rows[0]).toHaveTextContent("5.0%→3.0%trim 2.0");
    expect(rows[5]).toHaveTextContent("18%→30.1%raise 12.1");
    const after = rows.slice(0, 5).map((r) => Number(r.cells[3].textContent.replace("%", "")));
    const untouched = BOOK.holdings
      .filter((h) => !["SBIN", "AXISBANK", "LT", "ICICIBANK", "RELIANCE"].includes(h.ticker))
      .reduce((a, h) => a + h.weight_pct, 0);
    const cash = Number(rows[5].cells[3].textContent.replace("%", ""));
    // Shown weights after the plan + untouched holdings + cash after = the whole book (within display rounding).
    expect(Math.abs(after.reduce((a, b) => a + b, 0) + untouched + cash - 100)).toBeLessThanOrEqual(0.11);
    expect(within(plan).getByText("−6.9%")).toBeInTheDocument();
    expect(within(plan).getByText(S.stateInside)).toBeInTheDocument();
    expect(within(plan).getByText("Banking 26.7% → 19.9%")).toBeInTheDocument();
    expect(plan.textContent).not.toMatch(/\b(sell|buy|you should)\b/i);
  });

  it("changes the selection and the URL on click, and says the rule would do nothing inside the stop", async () => {
    renderAt();
    await heading();
    const [repo] = await cards();
    await userEvent.click(repo);
    expect(repo).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("where")).toHaveTextContent("/portfolio/what-if?key=repo_50");
    expect(detailTitle()).toHaveTextContent("If RBI raises rates by 0.5%");
    expect(screen.getByText(S.planNothing)).toBeInTheDocument();
    expect(screen.getByText(STRESS.results[0].plan_text ?? "")).toHaveClass("sr-only");
    const bar = screen.getByRole("img", { name: /Bar from 0 to −3.1%/ });
    expect(within(bar).getByText("this test −3.1%")).toBeInTheDocument();
    expect(within(bar).queryByText(/after the plan/)).toBeNull();
  });

  it("keeps the ?key= selection on reload", async () => {
    renderAt("/portfolio/what-if?key=it_15");
    await heading();
    const [, nifty, it15] = await cards();
    expect(it15).toHaveAttribute("aria-pressed", "true");
    expect(nifty).toHaveAttribute("aria-pressed", "false");
    expect(detailTitle()).toHaveTextContent("If IT stocks fall 15%");
  });

  it("moves focus between cards with the arrow keys", async () => {
    renderAt();
    await heading();
    const [repo, nifty, , inr] = await cards();
    nifty.focus();
    fireEvent.keyDown(nifty, { key: "ArrowRight" });
    expect(document.activeElement).not.toBe(nifty);
    repo.focus();
    fireEvent.keyDown(repo, { key: "ArrowLeft" });
    expect(document.activeElement).toBe(inr);
    fireEvent.keyDown(inr, { key: "ArrowRight" });
    expect(document.activeElement).toBe(repo);
    fireEvent.keyDown(repo, { key: "Enter" });
    expect(document.activeElement).toBe(repo);
  });

  it("disables Run what-if while every slider is at zero, then posts the non-zero shocks and adds a selected card", async () => {
    const posted: unknown[] = [];
    renderAt("/portfolio/what-if", {
      ...ROUTES,
      [`POST ${STRESS_PATH}`]: (init) => {
        posted.push(JSON.parse(typeof init?.body === "string" ? init.body : "null"));
        return jsonResponse({ ...CUSTOM, key: "whatever" });
      },
    });
    await heading();
    await cards();
    const run = screen.getByRole("button", { name: S.run });
    expect(run).toBeDisabled();
    const nifty = screen.getByRole("slider", { name: S.sNifty });
    fireEvent.change(nifty, { target: { value: "-5" } });
    expect(nifty).toHaveAttribute("aria-valuetext", "minus 5 percent");
    fireEvent.change(screen.getByRole("slider", { name: S.sRepo }), { target: { value: "25" } });
    fireEvent.change(screen.getByRole("slider", { name: S.sRupee }), { target: { value: "-2" } });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: S.sectorPick }), "Banking");
    fireEvent.change(screen.getByRole("slider", { name: S.sSector }), { target: { value: "-10" } });
    expect(screen.getByRole("slider", { name: S.sRepo })).toHaveAttribute("aria-valuetext", "25 basis points");
    expect(run).toBeEnabled();
    await userEvent.click(run);
    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("key=custom");
    });
    expect(posted).toEqual([
      {
        label: "NIFTY −5%, repo +25 bps, rupee −2%, Banking −10%",
        shocks: { nifty_pct: -5, repo_bps: 25, usdinr_pct: 2, sector: { Banking: -10 } },
      },
    ]);
    const all = await cards();
    expect(all).toHaveLength(5);
    expect(all[4]).toHaveAttribute("aria-pressed", "true");
    expect(within(all[4]).getByText(S.plain_custom)).toBeInTheDocument();
    expect(within(all[4]).getByText("NIFTY −5%")).toBeInTheDocument();
    expect(detailTitle()).toHaveTextContent("Your own what-if (NIFTY −5%): what happens to the practice book");
  });

  it("shows an inline message when the custom run fails", async () => {
    renderAt("/portfolio/what-if", {
      ...ROUTES,
      [`POST ${STRESS_PATH}`]: () => jsonResponse({ detail: [{ msg: "bad" }] }, 422),
    });
    await heading();
    await cards();
    fireEvent.change(screen.getByRole("slider", { name: S.sNifty }), { target: { value: "-30" } });
    expect(screen.getByRole("slider", { name: S.sNifty })).toHaveValue("-20");
    await userEvent.click(screen.getByRole("button", { name: S.run }));
    expect(await screen.findByText(S.customError)).toBeInTheDocument();
    expect(await cards()).toHaveLength(4);
  });

  it("shows an error card with Try again when the stress API is down, and the custom row is disabled", async () => {
    let calls = 0;
    renderAt("/portfolio/what-if", {
      ...ROUTES,
      [`GET ${STRESS_PATH}`]: () => {
        calls += 1;
        return calls === 1 ? jsonResponse({ detail: "down", code: "internal" }, 500) : jsonResponse(STRESS);
      },
    });
    const alert = await screen.findByRole("alert", {}, { timeout: 10_000 });
    expect(within(alert).getByText(S.wiError)).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: S.sNifty })).toBeDisabled();
    await userEvent.click(within(alert).getByRole("button", { name: S.tryAgain }));
    expect(await cards()).toHaveLength(4);
  });

  it("says nothing moves for an all-cash book, and warns when the stop is already on", async () => {
    renderAt("/portfolio/what-if", {
      ...ROUTES,
      [`GET ${PORTFOLIO_PATH}`]: () =>
        jsonResponse({
          ...BOOK,
          holdings: [],
          cash_pct: 100,
          limits: [LIMITS[0], LIMITS[1], { ...LIMITS[2], state: "breach" }],
        }),
    });
    await heading();
    expect(await screen.findByText(S.allCash)).toBeInTheDocument();
    expect(screen.getByText(S.stopAlreadyOn)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: S.run })).toBeDisabled();
  });

  it("switches all labels to Hindi", async () => {
    renderAt("/portfolio/what-if", ROUTES, "hi");
    await heading(hi["page.whatIf"]);
    const all = within(await screen.findByRole("group", { name: H.cardsAria })).getAllByRole("button");
    expect(within(all[1]).getByText(H.plain_nifty_10)).toBeInTheDocument();
    expect(within(all[1]).getByText(H.tech_nifty_10)).toBeInTheDocument();
    expect(within(all[1]).getByText("−8% की रोक पार")).toBeInTheDocument();
    expect(screen.getByText(H.colWorst)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: H.run })).toBeInTheDocument();
    expect(screen.queryByText(en["page.whatIf"])).toBeNull();
  });
});
