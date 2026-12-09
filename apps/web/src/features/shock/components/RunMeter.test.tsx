import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import shock from "@/i18n/strings/shock";
import shockResult from "@/i18n/strings/shockResult";
import type { Run } from "@/types";
import { cost, feedItem, finalResult, RATE_HIKE } from "./__fixtures__/shockEvents";
import { SHOCK_RUN, renderUi } from "./__fixtures__/harness";
import LastRerunCost from "./LastRerunCost";
import ResultView from "./results/ResultView";
import RunMeter from "./RunMeter";
import ShockHeader from "./ShockHeader";
import SubmittedItem from "./SubmittedItem";

const en = shock.en;

describe("RunMeter", () => {
  it("time and cost so far, the timer as role=timer", () => {
    renderUi(<RunMeter seconds={21} cost={cost(14, 5.8, 21)} running />);
    expect(screen.getByRole("timer")).toHaveAccessibleName("Time so far: 0 minutes 21 seconds");
    expect(screen.getByRole("timer")).toHaveTextContent("0:21");
    expect(screen.getByText("₹5.80")).toBeInTheDocument();
    expect(screen.getByText("14 calls")).toBeInTheDocument();
    expect(screen.getByText(en.usually)).toBeInTheDocument();
  });

  it("before any cost: ₹0 and 0 calls; over 90 s it says it is taking longer", () => {
    renderUi(<RunMeter seconds={95} cost={null} running />);
    expect(screen.getByText("₹0.00")).toBeInTheDocument();
    expect(screen.getByText("0 calls")).toBeInTheDocument();
    expect(screen.getByText(en.slow)).toBeInTheDocument();
  });
});

describe("LastRerunCost", () => {
  it("placeholder until a shock has run, then calls · ₹ · seconds", () => {
    const { unmount } = renderUi(<LastRerunCost run={null} />);
    expect(screen.getByText(en.costNone)).toBeInTheDocument();
    unmount();
    renderUi(<LastRerunCost run={SHOCK_RUN satisfies Run} />);
    expect(screen.getByText("23 calls · ₹9.40 · 38 s")).toBeInTheDocument();
  });
});

describe("SubmittedItem", () => {
  it("locked, as plain text, with how it was sent", () => {
    const hostile = feedItem({ title: "<img src=x onerror=alert(1)> RBI hikes" });
    const { container } = renderUi(<SubmittedItem item={hostile} locked />);
    expect(screen.getByText(en.locked)).toBeInTheDocument();
    expect(screen.getByText("<img src=x onerror=alert(1)> RBI hikes")).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(`${en.sentText} · says it is from rbi.org.in`)).toBeInTheDocument();
  });

  it("a link shows its unchecked preview; a PDF shows its pages; unlocked has no lock line", () => {
    const { unmount } = renderUi(
      <SubmittedItem item={feedItem({ url: "https://nse.in/x", claimed_source: null })} locked={false} />,
    );
    expect(screen.queryByText(en.locked)).toBeNull();
    expect(screen.getByText(`nse.in · ${en.linkNotChecked}`)).toBeInTheDocument();
    expect(screen.getByText(en.sentLink)).toBeInTheDocument();
    unmount();
    renderUi(
      <SubmittedItem
        item={feedItem({ url: "not a url", file_name: "a.pdf", file: { pages: 3, bytes: 9 }, claimed_source: null })}
        locked
      />,
    );
    expect(screen.getByText("a.pdf · 3 pages")).toBeInTheDocument();
    expect(screen.getByText(en.sentPdf)).toBeInTheDocument();
  });
});

describe("ShockHeader and ResultView", () => {
  it("the page name is part of the h1; the pill is a status with a word", () => {
    renderUi(<ShockHeader eyebrow="Market Shock" lead="A." tail="B." pill={{ tone: "warn", text: "Reconnecting…" }} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Market ShockA. B.");
    expect(screen.getByRole("status")).toHaveTextContent("Reconnecting…");
  });

  it("the result view states the verdict, the cost and the way back", () => {
    renderUi(<ResultView result={finalResult(RATE_HIKE)} />);
    expect(screen.getByText("Real news. We re-thought 2 stocks.")).toBeInTheDocument();
    expect(screen.getByText("₹9.40")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: shockResult.en.tryAnother })).toHaveAttribute("href", "/shock");
  });
});
