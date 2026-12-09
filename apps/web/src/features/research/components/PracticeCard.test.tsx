import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/research";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { Portfolio } from "@/types";
import { BOOK, FORECAST, RESEARCH, VERDICT } from "./__fixtures__/research";
import PracticeCard from "./PracticeCard";

const EN = strings.en;
const TRADES = "/api/portfolio/paper-trades";

afterEach(() => {
  vi.unstubAllGlobals();
});

function show(portfolio: Portfolio | null = BOOK, over: Partial<typeof RESEARCH> = {}) {
  const doc = { ...RESEARCH, ...over };
  const onAdded = vi.fn();
  const onFailed = vi.fn();
  render(
    <LangProvider>
      <MemoryRouter>
        <PracticeCard
          research={doc}
          forecast={doc.forecast ?? FORECAST}
          verdict={doc.verdict ?? VERDICT}
          portfolio={portfolio}
          onAdded={onAdded}
          onFailed={onFailed}
        />
      </MemoryRouter>
    </LangProvider>,
  );
  return { onAdded, onFailed };
}

const addButton = () => screen.getByRole("button", { name: EN.add });

describe("PracticeCard", () => {
  it("shows the size, the amount and both meters from previewTrade", () => {
    show();
    expect(screen.getByText("Judge suggests 4%")).toBeInTheDocument();
    expect(screen.getByText("(≈ ₹40,000 of practice money).")).toBeInTheDocument();
    expect(screen.getByText("This stock")).toBeInTheDocument();
    expect(screen.getByText("Banking becomes")).toBeInTheDocument();
    expect(screen.getByText("24%")).toBeInTheDocument();
    expect(screen.getAllByText("OK")).toHaveLength(2);
    expect(screen.getByText(EN.paperLine)).toBeInTheDocument();
  });

  it("posts the server's forecast id and switches to the held row on 200", async () => {
    const user = userEvent.setup();
    const fetch = mockFetch({ [TRADES]: () => jsonResponse({ portfolio: BOOK, trade: {} }) });
    const { onAdded } = show();
    await user.click(addButton());
    expect(await screen.findByText("In your practice portfolio · 4%")).toBeInTheDocument();
    expect(onAdded).toHaveBeenCalledWith(4);
    const init = (fetch.mock.calls[0] as unknown[])[1] as RequestInit;
    expect(JSON.parse(init.body as string)).toEqual({
      ticker: "HDFCBANK",
      target_weight_pct: 4,
      forecast_id: "F-0041",
    });
    expect(screen.getByRole("link", { name: EN.openPortfolio })).toHaveAttribute("href", "/portfolio");
  });

  it("shows the server's 422 refusal and adds nothing", async () => {
    const user = userEvent.setup();
    const detail = "Banking is at 29% of the 30% limit, so the most we can add is 1%.";
    mockFetch({ [TRADES]: () => jsonResponse({ code: "limit_sector", detail, max_allowed_pct: 1 }, 422) });
    const { onAdded } = show();
    await user.click(addButton());
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
    expect(onAdded).not.toHaveBeenCalled();
    expect(addButton()).toBeEnabled();
  });

  it("reports a failed request and leaves the button usable", async () => {
    const user = userEvent.setup();
    mockFetch({ [TRADES]: () => jsonResponse({ detail: "boom", code: "internal" }, 500) });
    const { onFailed } = show();
    await user.click(addButton());
    await vi.waitFor(() => {
      expect(onFailed).toHaveBeenCalled();
    });
    expect(addButton()).toBeEnabled();
  });

  it("blocks a sector breach before the click and says the most that fits", () => {
    show({ ...BOOK, sectors: [{ name: "Banking", weight_pct: 28 }] });
    expect(screen.getByRole("alert")).toHaveTextContent("This would take Banking to 32%. The most that fits is 2%.");
    expect(addButton()).toBeDisabled();
    expect(screen.getByText("Over the limit")).toBeInTheDocument();
  });

  it("blocks more than 10% in one stock", () => {
    show({ ...BOOK, sectors: [] }, { verdict: { ...VERDICT, suggested_weight_pct: 12 } });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "One stock can be at most 10% of practice money. The most that fits is 10%.",
    );
  });

  it("explains the cash floor when it is the binding limit", () => {
    show({ ...BOOK, cash_pct: 12 });
    expect(screen.getByRole("alert")).toHaveTextContent("The most that fits right now is 2%.");
  });

  it("is paused by the drawdown stop", () => {
    const limits: Portfolio["limits"] = [
      { key: "drawdown", label: "", current: -9, limit: -8, detail: "", state: "breach" },
    ];
    show({ ...BOOK, limits });
    expect(screen.getByText(EN.paused)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers no position when the Judge suggests 0", () => {
    show(BOOK, { verdict: { ...VERDICT, suggested_weight_pct: 0 } });
    expect(screen.getByText(EN.suggestsNone)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows the held row when the research says it is already held", () => {
    show(BOOK, { holding: { weight_pct: 4, value: 40_000 } });
    expect(screen.getByText("In your practice portfolio · 4%")).toBeInTheDocument();
  });

  it("still allows the add while the book loads", () => {
    show(null);
    expect(screen.getByText(EN.loadingPortfolio)).toBeInTheDocument();
    expect(addButton()).toBeEnabled();
  });
});
