import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/explain";
import type { Explain } from "@/types";
import { EXPLAIN_EN, EXPLAIN_HI, RESEARCH } from "./__fixtures__/explain";
import ExplainCard from "./ExplainCard";

function renderCard(ui: ReactElement, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <MemoryRouter>{ui}</MemoryRouter>
    </LangProvider>,
  );
}

const card = (explain: Explain = EXPLAIN_EN, extra: Partial<Parameters<typeof ExplainCard>[0]> = {}) => (
  <ExplainCard
    explain={explain}
    research={RESEARCH}
    highlight={null}
    player={<div>player</div>}
    onReceipt={vi.fn()}
    {...extra}
  />
);

describe("ExplainCard", () => {
  it("is an article with the business, the risk and the chance as labelled blocks, then the learning line", () => {
    renderCard(card());
    const article = screen.getByRole("article", { name: strings.en.cardAria });
    expect(article).toHaveAttribute("lang", "en");
    for (const label of [strings.en.business, strings.en.risk, strings.en.chance]) {
      expect(within(article).getByText(label)).toBeInTheDocument();
    }
    const learning = within(article).getByText(strings.en.learning);
    expect(learning.closest("p")).toHaveClass("font-bold", "text-[23px]");
    expect(within(article).getByText("player")).toBeInTheDocument();
  });

  it("states both chances in one sentence: the chance in indigo bold, the opposite in bold", () => {
    renderCard(card());
    const chance = screen.getByText("62 in 100");
    expect(chance.tagName).toBe("B");
    expect(chance).toHaveClass("text-dost-deep");
    const opp = screen.getByText(/which also means a 38 in 100 chance it doesn't/);
    expect(opp.tagName).toBe("B");
    expect(chance.closest("[data-s]")).toBe(opp.closest("[data-s]"));
  });

  it("shows the receipt chips of each paragraph and opens one", async () => {
    const onReceipt = vi.fn();
    renderCard(card(EXPLAIN_EN, { onReceipt }));
    const chips = screen.getAllByRole("button", { name: /Q2 results/ });
    expect(chips).toHaveLength(2);
    expect(screen.getAllByText(strings.en.receipts)).toHaveLength(1); // only under "The business"
    await userEvent.click(chips[0]);
    expect(onReceipt).toHaveBeenCalledWith("S1");
  });

  it("falls back to the verdict's first two receipts under the first paragraph", () => {
    renderCard(card({ ...EXPLAIN_EN, paragraph_receipts: undefined }));
    expect(screen.getAllByRole("button", { name: /Q2 results/ })).toHaveLength(2);
  });

  it("hides receipts, the run and the date when research failed", () => {
    renderCard(card(EXPLAIN_EN, { research: null }));
    expect(screen.queryByRole("button", { name: /Q2 results/ })).toBeNull();
    expect(screen.queryByText(/Run #/)).toBeNull();
    expect(screen.getByText("HDFCBANK")).toBeInTheDocument();
    expect(screen.getByText(/forecast F-0281 v1/)).toBeInTheDocument();
  });

  it("shows the price line and the run, forecast and version", () => {
    renderCard(card());
    expect(screen.getByText(/HDFC Bank · Banking · ₹1,004.75/)).toBeInTheDocument();
    expect(screen.getByText(/Run #7 · forecast F-0281 v1 · 9 Dec, 15:30 IST/)).toBeInTheDocument();
  });

  it("marks a falling price with a down arrow", () => {
    renderCard(card(EXPLAIN_EN, { research: { ...RESEARCH, change_pct: -1.2 } }));
    expect(screen.getByText(/▼/)).toHaveClass("down");
  });

  it("highlights exactly the sentence being read, with a 'now reading' pill on its block", () => {
    renderCard(card(EXPLAIN_EN, { highlight: { kind: "sentence", index: 3 } }));
    const marks = document.querySelectorAll("mark[aria-current='true']");
    expect(marks).toHaveLength(1);
    expect(marks[0]).toHaveTextContent(/^The risk: if RBI raises/);
    expect(marks[0]).toHaveClass("hl", "underline");
    const pill = screen.getByText(strings.en.nowReading);
    expect(pill.closest("div")).toHaveTextContent(strings.en.risk);
  });

  it("highlights the guardrail line while the spoken guardrail is read", () => {
    renderCard(card(EXPLAIN_EN, { highlight: { kind: "guardrail" } }));
    expect(document.querySelector("mark")).toBeNull();
    expect(document.querySelector("div[aria-current='true']")).toHaveTextContent(/We teach, we don't tip/);
  });

  it("links to the research receipts and the debate for the same stock", () => {
    renderCard(card());
    expect(screen.getByRole("link", { name: strings.en.seeReceipts })).toHaveAttribute(
      "href",
      "/research/HDFCBANK?tab=team",
    );
    expect(screen.getByRole("link", { name: strings.en.seeDebate })).toHaveAttribute(
      "href",
      "/research/HDFCBANK?tab=team#debate",
    );
  });

  it("renders the Hindi card in Devanagari with lang=hi and the checked badge", () => {
    renderCard(card(EXPLAIN_HI), "hi");
    const article = screen.getByRole("article", { name: strings.hi.cardAria });
    expect(article).toHaveAttribute("lang", "hi");
    expect(article).toHaveClass("deva");
    expect(screen.getByText(strings.hi.reviewed)).toBeInTheDocument();
    expect(screen.getByText(strings.hi.learning).closest("p")).toHaveClass("leading-[37px]");
  });

  it("replaces the badge with the 'not yet double-checked' note when Hindi was not reviewed", () => {
    renderCard(card({ ...EXPLAIN_HI, reviewed: false }), "hi");
    expect(screen.queryByText(strings.hi.reviewed)).toBeNull();
    expect(screen.getByText(strings.hi.notReviewed)).toBeInTheDocument();
  });

  it("shows a note above the text when English stands in for Hindi", () => {
    renderCard(card(EXPLAIN_EN, { note: strings.hi.hindiPending }), "hi");
    expect(screen.getByRole("status")).toHaveTextContent(strings.hi.hindiPending);
    expect(screen.getByRole("article")).toHaveAttribute("lang", "en");
  });

  it("drops to 21px for long text so the card never scrolls", () => {
    const long = { ...EXPLAIN_EN, paragraphs: ["A long sentence about the bank. ".repeat(12), "Risk."] };
    renderCard(card(long));
    expect(screen.getByText(strings.en.learning).closest("p")).toHaveClass("text-[21px]");
    renderCard(card({ ...EXPLAIN_HI, paragraphs: long.paragraphs }), "hi");
    expect(screen.getByText(strings.hi.learning).closest("p")).toHaveClass("leading-[35px]");
  });

  it("labels a third paragraph 'Also' and never tells the reader what to do", () => {
    const three = { ...EXPLAIN_EN, paragraphs: [...EXPLAIN_EN.paragraphs, "Deposits grew too."] };
    renderCard(card(three));
    expect(screen.getByText(strings.en.also)).toBeInTheDocument();
    expect(screen.getByRole("article").textContent).not.toMatch(/\b(buy|sell|hold|you should)\b/i);
  });
});
