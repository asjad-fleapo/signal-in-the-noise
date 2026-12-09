import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import type { Claim, Lang, Receipt, Turn } from "@/types";
import ChatBubble from "./ChatBubble";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const receipt = (label: string, chip: string) => ({ label, chip, is_new: label === "S7" }) as Receipt;
const claim = (id: string, support: Claim["support"], original: string | null = null) =>
  ({ id, support, original_text: original }) as Claim;

const RECEIPTS = [receipt("S1", "Q2 results, p.4"), receipt("S7", "RBI press release")];
const CLAIMS = [claim("c1", "supported"), claim("c2", "reworded", "deposits are catching up"), claim("c9", "cut")];
const TURN: Turn = {
  id: "t1",
  agent: "bull",
  round: 1,
  text: "Margins are rising.",
  claim_ids: ["c1", "c2"],
  receipts: ["S1", "S7"],
};

describe("ChatBubble", () => {
  it("names the agent in words and shows the bubble", () => {
    renderIn(<ChatBubble turn={TURN} claims={CLAIMS} receipts={RECEIPTS} />);
    const turn = screen.getByRole("article", { name: "Bull" });
    expect(turn).toHaveTextContent("Bull finds the good news");
    expect(turn.querySelector(".bub-bull")).toHaveTextContent("Margins are rising.");
    expect(turn.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("shows a support badge for each of its own claims and what a reworded claim was", () => {
    const { container } = renderIn(<ChatBubble turn={TURN} claims={CLAIMS} receipts={RECEIPTS} />);
    expect(container.querySelectorAll(".cs")).toHaveLength(2);
    expect(container).toHaveTextContent("was “deposits are catching up”");
    expect(container.querySelector(".cs-cut")).toBeNull();
  });

  it("lists its receipts as chips that open the drawer", async () => {
    const onReceipt = vi.fn();
    renderIn(<ChatBubble turn={TURN} claims={CLAIMS} receipts={RECEIPTS} activeReceipt="S7" onReceipt={onReceipt} />);
    expect(screen.getByText("Why I think this")).toHaveClass("why", "uppercase");
    expect(screen.getByRole("button", { name: "Receipt S7: RBI press release" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByRole("button", { name: /S7/ })).toHaveClass("new");
    await userEvent.click(screen.getByRole("button", { name: /S1/ }));
    expect(onReceipt).toHaveBeenCalledWith("S1");
  });

  it("skips a missing receipt with a warning instead of drawing a dead chip", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    renderIn(<ChatBubble turn={{ ...TURN, receipts: ["S1", "S3"] }} claims={CLAIMS} receipts={RECEIPTS} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(warn).toHaveBeenCalledWith("receipt S3 is missing");
    await userEvent.click(screen.getByRole("button")); // no onReceipt: nothing breaks
  });

  it("shows no badge or receipt row for a turn without claims or receipts", () => {
    renderIn(
      <ChatBubble turn={{ ...TURN, agent: "bear", claim_ids: [], receipts: [] }} claims={CLAIMS} receipts={[]} />,
    );
    expect(screen.queryByText("Why I think this")).not.toBeInTheDocument();
    expect(document.querySelector(".cs")).toBeNull();
  });

  it("announces a writing agent instead of its text", () => {
    renderIn(<ChatBubble turn={{ ...TURN, agent: "skeptic" }} claims={CLAIMS} receipts={RECEIPTS} typing />);
    expect(screen.getByRole("status")).toHaveTextContent("Skeptic is writing");
    expect(screen.queryByText("Margins are rising.")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("speaks Hindi around the English agent text", () => {
    renderIn(<ChatBubble turn={{ ...TURN, agent: "judge" }} claims={CLAIMS} receipts={RECEIPTS} />, "hi");
    expect(screen.getByRole("article", { name: "जज" })).toHaveTextContent("जज सब तौलता है");
    expect(screen.getByText("मैं ऐसा क्यों सोचता हूँ")).toBeInTheDocument();
    expect(screen.getByText("Margins are rising.")).toBeInTheDocument();
  });
});
