import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import shock from "@/i18n/strings/shock";
import { FORECASTS, forecast, renderUi } from "./__fixtures__/harness";
import { finalResult, RATE_HIKE } from "./__fixtures__/shockEvents";
import { SHOCK_WATCH } from "./constants";
import WatchGrid from "./WatchGrid";

const en = shock.en;

describe("WatchGrid", () => {
  it("now: four tiles with the committed chance, a matching dot grid and a research link", () => {
    renderUi(<WatchGrid tickers={SHOCK_WATCH} forecasts={FORECASTS.forecasts} mode="now" />);
    const tiles = within(screen.getByRole("list", { name: en.tilesAria })).getAllByRole("link");
    expect(tiles).toHaveLength(4);
    expect(tiles[0]).toHaveAttribute("href", "/research/HDFCBANK");
    expect(tiles[0]).toHaveAccessibleName("HDFCBANK: 62 out of 100");
    expect(within(tiles[0]).getByRole("img")).toHaveAccessibleName(/62/);
    expect(tiles[0].querySelectorAll(".dg.on")).toHaveLength(62);
    expect(tiles[3].querySelectorAll(".dg.on")).toHaveLength(47);
  });

  it("now: a revised stock shows 'was'; a stock with no forecast shows n/a", () => {
    const revised = forecast("HDFCBANK", 54, { prev: { p_yes: 62, band: [55, 68], version: 1, committed_at: "x" } });
    renderUi(<WatchGrid tickers={["HDFCBANK", "INFY"]} forecasts={[revised]} mode="now" />);
    expect(screen.getByText("was 62")).toBeInTheDocument();
    expect(screen.getByText(en.notAvailable)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "INFY" })).toBeInTheDocument();
  });

  it("updating: grey 'was' tiles until a stock's own diff arrives, then old → new with the change in words", () => {
    const [hdfc] = finalResult(RATE_HIKE).diffs;
    renderUi(<WatchGrid tickers={SHOCK_WATCH} forecasts={FORECASTS.forecasts} mode="updating" diffs={[hdfc]} />);
    expect(screen.getByText(en.updating)).toBeInTheDocument();
    const tiles = within(screen.getByRole("list", { name: en.beforeHeader })).getAllByRole("listitem");
    expect(tiles[0]).toHaveTextContent("62");
    expect(tiles[0]).toHaveTextContent("54");
    expect(tiles[0]).toHaveTextContent("▼ 8");
    expect(tiles[1]).toHaveTextContent(`59${en.was}`);
  });

  it("updating: a rise reads ▲; a stopped run says 'unchanged'; at most four tiles", () => {
    const up = { ...finalResult(RATE_HIKE).diffs[0], after: 66 };
    renderUi(<WatchGrid tickers={[...SHOCK_WATCH, "INFY"]} forecasts={[]} mode="updating" diffs={[up]} unchanged />);
    expect(screen.getByText(en.unchanged)).toBeInTheDocument();
    const tiles = within(screen.getByRole("list", { name: en.beforeHeader })).getAllByRole("listitem");
    expect(tiles).toHaveLength(4);
    expect(tiles[0]).toHaveTextContent("▲ 4");
    expect(tiles[1]).toHaveTextContent(en.notAvailable);
  });
});
