import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import shock from "@/i18n/strings/shock";
import { renderUi } from "./__fixtures__/harness";
import { RECEIPT_S7 } from "./__fixtures__/shockEvents";
import LiveDebate from "./LiveDebate";
import ReceiptSheet from "./ReceiptSheet";
import type { LiveTurn } from "./shockReducer";

const en = shock.en;
const turn = (
  id: string,
  agent: LiveTurn["agent"],
  text: string,
  typing = false,
  receipts: string[] = [],
): LiveTurn => ({
  id,
  agent,
  round: 1,
  text,
  claim_ids: [],
  receipts,
  typing,
});

describe("LiveDebate", () => {
  it("named bubbles with their receipts, then typing dots for the next agent", async () => {
    const onReceipt = vi.fn();
    renderUi(
      <LiveDebate
        ticker="HDFCBANK"
        turns={[turn("a", "bear", "Deposit costs go up first.", false, ["S7"]), turn("b", "bull", "", true)]}
        receipts={[RECEIPT_S7]}
        onReceipt={onReceipt}
      />,
    );
    const chat = screen.getByRole("region", { name: en.chatAria });
    expect(chat).toHaveAttribute("aria-live", "polite");
    expect(screen.getByRole("article", { name: "Bear" })).toHaveTextContent("Deposit costs go up first.");
    expect(screen.getByRole("article", { name: "Bull" }).querySelector(".typing")).not.toBeNull();
    expect(screen.getByText("Bull is typing.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /RBI press release/ }));
    expect(onReceipt).toHaveBeenCalledWith("S7");
  });

  it("folds earlier stocks and older bubbles into one line so nothing scrolls; ignored posts are counted", () => {
    const turns = ["a", "b", "c", "d", "e", "f"].map((id) => turn(id, "skeptic", `msg ${id}`));
    turns[5] = {
      ...turns[5],
      excluded: [
        { trust: "rejected", text: "x" },
        { trust: "rejected", text: "y" },
      ],
    };
    renderUi(<LiveDebate ticker="ICICIBANK" turns={turns} receipts={[]} earlier={[{ name: "HDFC Bank", n: 3 }]} />);
    expect(screen.getByText("HDFC Bank: 3 messages · 2 earlier messages")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(screen.queryByText("msg a")).toBeNull();
    expect(screen.getByText("2 posts ignored")).toBeInTheDocument();
  });
});

describe("ReceiptSheet", () => {
  it("opens with the quote, plain words and source; closes on the close button", async () => {
    const onClose = vi.fn();
    renderUi(<ReceiptSheet receipt={RECEIPT_S7} onClose={onClose} />);
    const dialog = screen.getByRole("dialog", { name: "RBI press release" });
    expect(dialog).toHaveTextContent("Receipt S7 · new");
    expect(dialog).toHaveTextContent(RECEIPT_S7.passage.quote);
    expect(dialog).toHaveTextContent(RECEIPT_S7.plain.en);
    expect(screen.getByRole("link", { name: en.openSource })).toHaveAttribute("href", "/sources/src_rbi_mpc");
    await userEvent.click(screen.getByRole("button", { name: /close/i }));
    expect(onClose).toHaveBeenCalled();
  });

  it("renders nothing when closed", () => {
    renderUi(<ReceiptSheet receipt={null} onClose={() => undefined} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
