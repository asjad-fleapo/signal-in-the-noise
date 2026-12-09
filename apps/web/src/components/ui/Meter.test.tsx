import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import Meter from "./Meter";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const fill = (c: HTMLElement) => c.querySelector<HTMLElement>(".meter > span");

describe("Meter", () => {
  it.each([
    ["ok", "OK", "ठीक", "i-check", "bg-bull", "text-bull-deep"],
    ["near", "Close to limit", "सीमा के पास", "i-tri", "bg-skep", "text-skep-deep"],
    ["breach", "Over the limit", "सीमा से ऊपर", "i-x", "bg-bear", "text-bear-deep"],
  ] as const)("shows the %s state as an icon and a word", (state, en, hi, icon, bg, text) => {
    const { container, getByText, unmount } = renderIn(
      <Meter label="Largest single stock" current={9.2} limit={10} state={state} />,
    );
    expect(fill(container)).toHaveClass(bg);
    const word = getByText(en);
    expect(word).toHaveClass(text);
    expect(word.querySelector("use")).toHaveAttribute("href", `#${icon}`);
    unmount();
    renderIn(<Meter label="x" current={9.2} limit={10} state={state} />, "hi");
    expect(document.body).toHaveTextContent(hi);
  });

  it("shows current against the limit, with the detail muted", () => {
    const { container } = renderIn(
      <Meter label="Largest single stock" detail="RELIANCE" current={9.2} limit={10} state="near" />,
    );
    expect(container).toHaveTextContent("Largest single stock RELIANCE9.2% of 10%");
  });

  it("draws the fill against a track of 120% of the limit, with the mark at 83.3%", () => {
    const { container } = renderIn(<Meter label="x" current={9.2} limit={10} state="near" />);
    expect(parseFloat(fill(container)?.style.width ?? "")).toBeCloseTo(76.67, 1);
    expect(container.querySelector(".lim")).toHaveClass("left-[83.3%]!");
    expect(container.querySelector(".meter")).toHaveAttribute("aria-hidden", "true");
  });

  it("uses absolute values for drawdown and caps a breach at the end of the track", () => {
    const { container } = renderIn(<Meter label="Dip" current={-8.4} limit={-8} state="breach" />);
    expect(parseFloat(fill(container)?.style.width ?? "")).toBeCloseTo(87.5, 1);
    expect(container).toHaveTextContent("−8.4% of −8%");
    const capped = renderIn(<Meter label="y" current={50} limit={10} state="breach" />);
    expect(fill(capped.container)?.style.width).toBe("100%");
  });

  it("draws an empty track when there is no limit, and accepts a formatter", () => {
    const { container } = renderIn(<Meter label="x" current={3} limit={0} state="ok" format={(n) => `₹${n}`} />, "hi");
    expect(fill(container)?.style.width).toBe("0%");
    expect(container).toHaveTextContent("₹3 ₹0 में से");
  });
});
