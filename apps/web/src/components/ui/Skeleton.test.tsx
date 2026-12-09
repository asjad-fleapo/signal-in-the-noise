import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import Skeleton from "./Skeleton";

describe("Skeleton", () => {
  it("is a busy status with a hidden 'Loading' label in the given size", () => {
    render(
      <LangProvider>
        <Skeleton w={120} h="1rem" className="mt-2" />
      </LangProvider>,
    );
    const block = screen.getByRole("status");
    expect(block).toHaveAttribute("aria-busy", "true");
    expect(block).toHaveTextContent("Loading");
    expect(block).toHaveClass("sk", "mt-2", "motion-reduce:animate-none");
    expect(block).toHaveStyle({ width: "120px", height: "1rem" });
  });

  it("is hidden from screen readers when decorative", () => {
    const { container } = render(
      <LangProvider>
        <Skeleton decorative />
      </LangProvider>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(container.querySelector(".sk")).toHaveAttribute("aria-hidden", "true");
  });
});
