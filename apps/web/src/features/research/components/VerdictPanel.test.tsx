import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import strings from "@/i18n/strings/research";
import { jsonResponse } from "@/test/fixtures";
import type { Research } from "@/types";
import { calls, DOC, PAGE_TEST, ready, renderResearch, ROUTES, WAIT_MS, where } from "./__fixtures__/harness";
import { FORECAST, RESEARCH, sectionOf } from "./__fixtures__/research";

const EN = strings.en;
const VERDICT_URL = "/research/HDFCBANK?tab=verdict";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

const withDoc = (doc: Partial<Research>) => ({ ...ROUTES, [DOC]: () => jsonResponse({ ...RESEARCH, ...doc }) });

describe("Verdict tab", PAGE_TEST, () => {
  it("shows one integer everywhere: big number, filled dots and both chances in the sentence", async () => {
    const { view } = renderResearch(VERDICT_URL);
    await ready();
    expect(screen.getByTestId("big-number")).toHaveTextContent("57");
    expect(view.container.ownerDocument.querySelectorAll(".dg.on")).toHaveLength(57);
    expect(screen.getByRole("img", { name: "57 of 100 dots filled" })).toBeInTheDocument();
    expect(screen.getByText(/57 in 100 chance it does better than the Nifty 50/)).toBeInTheDocument();
    expect(screen.getByText("and 43 in 100 it won't.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Chance to beat the Nifty 50 · by 6 Jan 2027" })).toBeInTheDocument();
  });

  it("shows the band from the API on a 0–100 bar", async () => {
    renderResearch(VERDICT_URL);
    await ready();
    expect(screen.getByText("48 to 66")).toBeInTheDocument();
    const bar = screen.getByRole("img", { name: "Range 48 to 66, centre 57" });
    expect(bar.querySelector('[data-part="band"]')).toHaveStyle({ left: "48%", width: "18%" });
    expect(bar.querySelector('[data-part="tick"]')).toHaveStyle({ left: "57%" });
  });

  it("labels the calibration tile and the Brier line BACKTEST and never claims a live result", async () => {
    renderResearch(VERDICT_URL);
    await ready();
    const line = await screen.findByTestId("brier-line");
    expect(within(line).getByText("BACKTEST")).toBeInTheDocument();
    expect(line).toHaveTextContent(
      "Brier 0.259 vs 0.250 for a coin flip, Jan 2024 – Oct 2026. Backtests can flatter. This live forecast is checked on 6 Jan 2027.",
    );
    expect(screen.getByText("When we said 55–60, it happened 53 times in 100 (n=140).")).toBeInTheDocument();
    expect(screen.getAllByText("BACKTEST").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText("LIVE")).not.toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/accuracy/i);
    const chance = sectionOf(line);
    expect(within(chance).getByText(/We teach, we don.t tip\./)).toBeInTheDocument();
  });

  it("says there are too few past cases, and hides the Brier line when the backtest is missing", async () => {
    const calibration_note = { ...RESEARCH.calibration_note, n: 12 };
    renderResearch(VERDICT_URL, {
      ...withDoc({ calibration_note }),
      "/api/calibration/backtest": () => jsonResponse({}, 500),
    });
    await ready();
    expect(screen.getByText(EN.pastCheckFew)).toBeInTheDocument();
    expect(screen.queryByTestId("brier-line")).not.toBeInTheDocument();
  });

  it("shows the old number struck and lost dots ringed after a shock", async () => {
    const forecast = {
      ...FORECAST,
      p_yes: 50,
      version: 2,
      reason: "RBI news 15:42",
      prev: { p_yes: 57, band: [48, 66] as [number, number], version: 1, committed_at: "" },
    };
    renderResearch(VERDICT_URL, withDoc({ forecast }));
    await ready();
    expect(screen.getByTestId("big-number")).toHaveTextContent("50");
    expect(document.querySelector("s")).toHaveTextContent("57");
    expect(document.querySelectorAll(".dg.lost")).toHaveLength(7);
    expect(screen.getByRole("link", { name: "v2 · RBI news 15:42" })).toHaveAttribute("href", "/shock");
  });

  it("falls back to a plain eyebrow when the question has no date", async () => {
    renderResearch(VERDICT_URL, withDoc({ forecast: { ...FORECAST, question: "Beats NIFTY 50?" } }));
    await ready();
    expect(screen.getByRole("heading", { name: EN.chanceEyebrowPlain })).toBeInTheDocument();
  });

  it("shows the Judge's text, at most three points a side, the support bar and the explain links", async () => {
    const user = userEvent.setup();
    renderResearch(VERDICT_URL);
    await ready();
    expect(screen.getByText("“A small edge, not a strong one.”")).toBeInTheDocument();
    const up = screen.getByRole("heading", { name: EN.forTitle }).parentElement ?? document.body;
    expect(within(up).getAllByRole("listitem")).toHaveLength(3);
    const bar = screen.getByRole("img", { name: "9 claims: 5 checked, 1 reworded, 1 opinion, 2 cut" });
    expect(bar.querySelector('[data-segment="supported"]')).toHaveStyle({ flex: "5" });
    expect(bar.querySelector('[data-segment="cut"]')).toHaveStyle({ flex: "2" });
    const links = screen.getByRole("navigation", { name: EN.explainSimple });
    expect(within(links).getByRole("link", { name: /Listen/ })).toHaveAttribute("href", "/explain/HDFCBANK?listen=1");
    await user.click(screen.getByRole("button", { name: "See all 3 receipts" }));
    await where("receipt=S1");
  });

  it("switches the page to Hindi from the Hindi explain link", async () => {
    const user = userEvent.setup();
    renderResearch(VERDICT_URL);
    await ready();
    await user.click(screen.getByRole("link", { name: "हिंदी में समझिए" }));
    await where("/explain/HDFCBANK");
    expect(localStorage.getItem("dost.lang")).toBe("hi");
  });

  it("changes every label in Hindi, keeps PAPER and BACKTEST in Latin and the passage untranslated", async () => {
    const user = userEvent.setup();
    renderResearch(VERDICT_URL, ROUTES, "hi");
    await ready();
    expect(screen.getByRole("tab", { name: strings.hi.tabVerdict })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: strings.hi.practiceTitle })).toBeInTheDocument();
    expect(screen.getAllByText("BACKTEST").length).toBeGreaterThan(0);
    const practice = sectionOf(screen.getByRole("heading", { name: strings.hi.practiceTitle }));
    expect(within(practice).getByText("PAPER")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: /^रसीद S2/ })[0]);
    const dialog = await screen.findByRole("dialog", undefined, { timeout: WAIT_MS });
    expect(within(dialog).getByText("1.11% of gross advances")).toBeInTheDocument();
    expect(within(dialog).getByText("S2 के आसान शब्द।")).toBeInTheDocument();
    await waitFor(() => {
      expect(within(dialog).getByText("रसीद 3 में से 2")).toBeInTheDocument();
    });
  });

  it("adds on paper, toasts, refreshes the shell and links to the portfolio", async () => {
    const user = userEvent.setup();
    const { fetch } = renderResearch(VERDICT_URL, {
      ...ROUTES,
      "/api/portfolio/paper-trades": () => jsonResponse({ portfolio: {}, trade: {} }),
    });
    await ready();
    const before = calls(fetch, "/api/portfolio");
    await user.click(await screen.findByRole("button", { name: EN.add }, { timeout: WAIT_MS }));
    expect(await screen.findByText("Added on paper: HDFC Bank at 4%.")).toBeInTheDocument();
    await waitFor(() => {
      expect(calls(fetch, "/api/portfolio")).toBeGreaterThan(before);
    });
    await user.click(screen.getByRole("button", { name: EN.viewPortfolio }));
    await where(/^\/portfolio$/);
  });

  it("toasts a failed add and lets the toast be dismissed", async () => {
    const user = userEvent.setup();
    renderResearch(VERDICT_URL, {
      ...ROUTES,
      "/api/portfolio/paper-trades": () => jsonResponse({ detail: "down", code: "internal" }, 503),
    });
    await ready();
    await user.click(await screen.findByRole("button", { name: EN.add }, { timeout: WAIT_MS }));
    expect(await screen.findByText(EN.addFailed)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(EN.addFailed)).not.toBeInTheDocument();
  });

  it("has no trade-call words on the page", async () => {
    renderResearch(VERDICT_URL);
    await ready();
    expect(document.body.textContent).not.toMatch(/\b(buy|sell|target price)\b/i);
  });
});
