import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import shock from "@/i18n/strings/shock";
import { renderUi } from "./__fixtures__/harness";
import { FAKE_FRAUD, RATE_HIKE, type Recorded, TRICK_PDF } from "./__fixtures__/shockEvents";
import { deriveSteps } from "./deriveSteps";
import { type ShockAction, replay } from "./shockReducer";
import StepList from "./StepList";

const en = shock.en;
const stepsAt = (events: readonly Recorded[], n = events.length, broken = false) =>
  deriveSteps(replay(events.slice(0, n).map((e) => ({ type: e.event, data: e.data, at: e.t }) as ShockAction)), broken);
const rows = () => within(screen.getByRole("list", { name: en.stepsAria })).getAllByRole("listitem");

describe("StepList", () => {
  it("frame 10: seven numbered pending steps with the exact titles and hints", () => {
    renderUi(<StepList steps={deriveSteps(null)} showHints />);
    const items = rows();
    expect(items.map((li) => li.querySelector(".bx")?.textContent)).toEqual(["1", "2", "3", "4", "5", "6", "7"]);
    for (const [i, title] of [
      en.stepReceived,
      en.stepScan,
      en.stepVerify,
      en.stepResearch,
      en.stepDebate,
      en.stepJudge,
      en.stepRisk,
    ].entries()) {
      expect(items[i]).toHaveTextContent(title);
      expect(items[i]).toHaveTextContent(en.statePending);
    }
    expect(items[1]).toHaveTextContent(en.stepScanHint);
    expect(screen.getByRole("list", { name: en.stepsAria })).not.toHaveAttribute("aria-live");
  });

  it("mid-run: done steps with time and checks, the new receipt, the active step marked current", async () => {
    const onReceipt = vi.fn();
    const n = RATE_HIKE.findIndex((e) => e.event === "turn" && e.data.turn.id === "t_hdfc_bull_1") + 1;
    const steps = stepsAt(RATE_HIKE, n);
    const activeAt = steps[4].activeAt ?? 0;
    renderUi(<StepList steps={steps} now={activeAt + 10_400} onReceipt={onReceipt} />);
    const items = rows();
    expect(screen.getByRole("list", { name: en.stepsAria })).toHaveAttribute("aria-live", "polite");
    expect(items[0]).toHaveTextContent("RBI repo rate +25 bps → 5.75%");
    expect(items[0]).toHaveTextContent("0.1 s");
    expect(items[0]).toHaveTextContent(en.stateDone);
    expect(items[2]).toHaveTextContent("RBI website");
    expect(items[2]).toHaveTextContent("press release found");
    expect(items[2]).toHaveTextContent("6 s");
    expect(items[3]).toHaveTextContent(en.addedOne);
    expect(items[3]).toHaveTextContent(en.newTag);
    expect(items[4]).toHaveAttribute("aria-current", "step");
    expect(items[4]).toHaveTextContent("10 s…");
    expect(items[4]).toHaveTextContent("Bear and Skeptic done. Bull is typing.");
    expect(items[5]).not.toHaveAttribute("aria-current");
    await userEvent.click(within(items[3]).getByRole("button", { name: /RBI press release/ }));
    expect(onReceipt).toHaveBeenCalledWith("S7");
  });

  it("fake fraud: step 3 red with its detail, steps 4–7 struck through as 'Not needed'", () => {
    renderUi(<StepList steps={stepsAt(FAKE_FRAUD)} />);
    const items = rows();
    expect(items[2]).toHaveClass("fail");
    expect(items[2]).toHaveTextContent("Fake: no official source");
    expect(items[2]).toHaveTextContent(en.stateFail);
    expect(items[2]).toHaveTextContent("No official notice");
    for (const li of items.slice(3)) {
      expect(li).toHaveClass("skip");
      expect(li).toHaveTextContent(en.notNeeded);
    }
  });

  it("trick PDF: step 2 red, scan checks failed", () => {
    renderUi(<StepList steps={stepsAt(TRICK_PDF)} />);
    const items = rows();
    expect(items[1]).toHaveClass("fail");
    expect(items[1]).toHaveTextContent("Hidden text on page 3");
    expect(items[1]).toHaveTextContent("white on white");
  });

  it("a break: the running step turns amber with 'broke on our side'", () => {
    const n = RATE_HIKE.findIndex((e) => e.event === "step" && e.data.step === "judge") + 1;
    renderUi(<StepList steps={stepsAt(RATE_HIKE, n, true)} />);
    const judge = rows()[5];
    expect(judge).toHaveClass("warn");
    expect(judge).toHaveTextContent(en.brokeStep);
    expect(judge).toHaveTextContent(en.stateWarn);
    expect(rows()[6]).not.toHaveClass("skip");
  });

  it("several new receipts read in the plural; an active step without a start time shows no counter", () => {
    const steps = deriveSteps(null).map((s) =>
      s.key === "research" ? { ...s, state: "active" as const, receipts: [RECEIPT("S7"), RECEIPT("S8")] } : s,
    );
    renderUi(<StepList steps={steps} />);
    expect(rows()[3]).toHaveTextContent("Added 2 new receipts");
    expect(rows()[3]).not.toHaveTextContent("s…");
  });
});

function RECEIPT(label: string) {
  const r = RATE_HIKE.find((e) => e.event === "receipt");
  if (r?.event !== "receipt") throw new Error("fixture has no receipt");
  return { ...r.data, label };
}
