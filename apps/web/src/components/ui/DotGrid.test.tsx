import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import type { Lang } from "@/types";
import DotGrid, { DotChange } from "./DotGrid";

function renderIn(ui: ReactElement, lang: Lang = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(<LangProvider>{ui}</LangProvider>);
}

const count = (el: HTMLElement, cls: string) => el.querySelectorAll(`.dg.${cls}`).length;

describe("DotGrid", () => {
  it("fills p of 100 dots and says so", () => {
    renderIn(<DotGrid p={62} />);
    const grid = screen.getByRole("img", { name: "62 of 100 dots filled" });
    expect(grid.querySelectorAll(".dg")).toHaveLength(100);
    expect(count(grid, "on")).toBe(62);
    expect(count(grid, "lost") + count(grid, "gain")).toBe(0);
  });

  it("rings the dots lost since the last version", () => {
    renderIn(<DotGrid p={54} was={62} />);
    const grid = screen.getByRole("img", { name: "54 of 100 dots filled, was 62" });
    expect(count(grid, "on")).toBe(54);
    expect(count(grid, "lost")).toBe(8);
  });

  it("colours the dots gained since the last version", () => {
    renderIn(<DotGrid p={49} was={47} />);
    const grid = screen.getByRole("img", { name: "49 of 100 dots filled, was 47" });
    expect(count(grid, "on")).toBe(47);
    expect(count(grid, "gain")).toBe(2);
  });

  it("fills row by row from the top left", () => {
    renderIn(<DotGrid p={3} />);
    const dots = screen.getByRole("img").querySelectorAll(".dg");
    expect([0, 1, 2].map((i) => dots[i].className)).toEqual(["dg on", "dg on", "dg on"]);
    expect(dots[3].className).toBe("dg");
  });

  it("clamps out-of-range chances and warns", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    renderIn(<DotGrid p={140} />);
    expect(screen.getByRole("img", { name: "100 of 100 dots filled" })).toBeInTheDocument();
    expect(warn).toHaveBeenCalled();
  });

  it("sizes the grid and tones the filled dots", () => {
    renderIn(<DotGrid p={10} size={9} gap={3} tone="red" />);
    const grid = screen.getByRole("img");
    expect(grid.style.gridTemplateColumns).toBe("repeat(10, 9px)");
    expect(grid.style.gap).toBe("3px");
    expect(grid.style.getPropertyValue("--dg")).toBe("9px");
    expect(grid.style.getPropertyValue("--tone")).toBe("red");
  });

  it("labels the grid in Hindi", () => {
    renderIn(<DotGrid p={54} was={62} />, "hi");
    expect(screen.getByRole("img", { name: "100 में से 54 बिंदु भरे, पहले 62" })).toBeInTheDocument();
  });
});

describe("DotChange", () => {
  it("states a fall and a rise in text, with the arrows hidden from screen readers", () => {
    const { container, rerender } = renderIn(<DotChange was={62} now={54} className="mt-1.5" />);
    expect(container.querySelector("p")).toHaveClass("mt-1.5");
    expect(container.querySelector("[aria-hidden='true']")).toHaveTextContent("62 → 54 ▼ 8");
    expect(screen.getByText("down 8 from 62")).toHaveClass("sr-only");
    rerender(
      <LangProvider>
        <DotChange was={47} now={49} />
      </LangProvider>,
    );
    expect(container.querySelector(".up")).toHaveTextContent("▲");
    expect(screen.getByText("up 2 from 47")).toBeInTheDocument();
  });

  it("says nothing when the chance did not move", () => {
    const { container } = renderIn(<DotChange was={50} now={50} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("states the change in Hindi", () => {
    renderIn(<DotChange was={62} now={54} />, "hi");
    expect(screen.getByText("62 से 8 नीचे")).toBeInTheDocument();
  });
});
