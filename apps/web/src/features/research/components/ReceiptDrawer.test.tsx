import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/research";
import type { Research } from "@/types";
import { PAGE_TEST, ready, renderResearch, WAIT_MS, where } from "./__fixtures__/harness";
import { RECEIPTS, RESEARCH, S1_QUOTE } from "./__fixtures__/research";
import ReceiptDrawer from "./ReceiptDrawer";

const EN = strings.en;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

describe("Receipt drawer on the Research page", PAGE_TEST, () => {
  it("opens from a chip, highlights the exact quote, pages, and closes back to the chip", async () => {
    const user = userEvent.setup();
    renderResearch();
    await ready();
    const chip = screen.getAllByRole("button", { name: "Receipt S1: Q2 results, p.1" })[0];
    await user.click(chip);
    await where("/research/HDFCBANK?receipt=S1");
    const dialog = await screen.findByRole("dialog", undefined, { timeout: WAIT_MS });
    expect(chip).toHaveAttribute("aria-expanded", "true");
    expect(dialog.querySelector("mark")).toHaveTextContent(S1_QUOTE);
    expect(dialog.querySelector("mark")?.textContent).toBe(S1_QUOTE);
    expect(within(dialog).getByText("Highlights of the quarter.", { exact: false })).toHaveClass("text-muted");
    expect(within(dialog).getByText(EN.officialSource)).toBeInTheDocument();
    expect(within(dialog).getByText("NSE filing · 17 Oct 2026 · page 1 · bseindia.com")).toBeInTheDocument();
    expect(within(dialog).getByText("Used in 3 answers")).toBeInTheDocument();
    expect(within(dialog).getByText("Research found")).toBeInTheDocument();
    expect(within(dialog).getByText("Bull said")).toBeInTheDocument();
    expect(within(dialog).getByText("Bear said")).toBeInTheDocument();
    expect(within(dialog).getByText("Receipt 1 of 3")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: EN.previous })).toBeDisabled();
    expect(within(dialog).getByRole("link", { name: /Open the full document/ })).toHaveAttribute(
      "href",
      "/sources/src_hdfcbank_q2fy27?ticker=HDFCBANK&receipt=S1",
    );
    const ext = within(dialog).getByRole("link", { name: /Open on bseindia.com/ });
    expect(ext).toHaveAttribute("target", "_blank");
    expect(ext).toHaveAttribute("rel", "noopener noreferrer");

    await user.click(within(dialog).getByRole("button", { name: "Next: S2" }));
    await where("receipt=S2");
    expect(within(dialog).getByText("Receipt 2 of 3")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: EN.previous }));
    await where("receipt=S1");

    await user.keyboard("{Escape}");
    await where(/^\/research\/HDFCBANK$/);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(chip).toHaveFocus();
    });
  });

  it("opens on first paint from a deep link and closes with the close button", async () => {
    const user = userEvent.setup();
    renderResearch("/research/HDFCBANK?tab=verdict&receipt=S3");
    await screen.findByRole("dialog", undefined, { timeout: 10_000 });
    await waitFor(
      () => {
        expect(screen.getByRole("dialog")).toHaveTextContent("Receipt 3 of 3");
      },
      { timeout: WAIT_MS },
    );
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("button", { name: EN.nextPlain })).toBeDisabled();
    expect(within(dialog).getByText(EN.usedInNone)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    await where(/^\/research\/HDFCBANK\?tab=verdict$/);
  });

  it("drops an unknown receipt with a toast and no drawer", async () => {
    renderResearch("/research/HDFCBANK?tab=verdict&receipt=S99");
    expect(await screen.findByText(EN.unknownReceipt, undefined, { timeout: 10_000 })).toBeInTheDocument();
    await where(/^\/research\/HDFCBANK\?tab=verdict$/);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("ReceiptDrawer edge cases", () => {
  const show = (research: Research | null, label = "S1") =>
    render(
      <LangProvider>
        <MemoryRouter>
          <ReceiptDrawer label={label} research={research} onClose={vi.fn()} onGo={vi.fn()} />
        </MemoryRouter>
      </LangProvider>,
    );

  it("shows the label and skeletons while the research loads", () => {
    show(null);
    const dialog = screen.getByRole("dialog", { name: "Receipt · S1" });
    expect(dialog.querySelector('[aria-busy="true"]')).toBeInTheDocument();
  });

  it("handles a page-less, link-less, unverified, new receipt on stale research", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const base = RECEIPTS[1];
    const odd = {
      ...base,
      is_new: true,
      passage: { ...base.passage, page: null, quote: "not in the text", quote_start: 0, quote_end: 3 },
      source: { ...base.source, kind: "news" as const, url: null, trust: "unverified" as const },
    };
    show({ ...RESEARCH, status: "stale", findings: [], claims: [RESEARCH.claims[1]], receipts: [odd] }, "S2");
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(EN.exactLine)).toBeInTheDocument();
    expect(within(dialog).getByText(EN.withoutContext)).toBeInTheDocument();
    expect(within(dialog).getByText("Not confirmed yet")).toBeInTheDocument();
    expect(within(dialog).getByText(EN.newPill)).toBeInTheDocument();
    expect(within(dialog).getByText("From run #4. A newer run is in progress.")).toBeInTheDocument();
    expect(within(dialog).getByText("Used in 1 answer")).toBeInTheDocument();
    expect(within(dialog).queryByRole("link", { name: /Open on/ })).not.toBeInTheDocument();
    expect(within(dialog).getByText("News · 17 Oct 2026 · bseindia.com")).toBeInTheDocument();
    expect(warn).toHaveBeenCalledWith("receipt from an unverified source", base.source.id);
  });

  it("labels a verified non-official source with the trust words", () => {
    const r = { ...RECEIPTS[0], source: { ...RECEIPTS[0].source, kind: "prices" as const } };
    show({ ...RESEARCH, receipts: [r] });
    expect(screen.getByText("Checked & true")).toBeInTheDocument();
  });
});
