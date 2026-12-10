import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { QUEUED } from "@/features/portfolio/components/__fixtures__/portfolio";
import { LangProvider } from "@/i18n";
import type { Portfolio } from "@/types";
import { PORTFOLIO } from "./__fixtures__/home";
import PortfolioMini from "./PortfolioMini";

const noop = () => undefined;

function renderMini(portfolio: Portfolio, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <MemoryRouter>
        <PortfolioMini portfolio={portfolio} failed={false} onRetry={noop} />
      </MemoryRouter>
    </LangProvider>,
  );
}

describe("PortfolioMini waiting line", () => {
  it("says nothing about waiting changes when none is queued", () => {
    renderMini(PORTFOLIO);
    expect(screen.queryByText(/waiting/)).toBeNull();
  });

  it("says one change waits and the close it fills at", () => {
    renderMini({ ...PORTFOLIO, queued: QUEUED.slice(0, 1) });
    expect(screen.getByText("1 practice change waiting · fills at the close on 11 Dec")).toBeInTheDocument();
  });

  it("counts many changes with the next fill date, in English and Hindi", () => {
    const { unmount } = renderMini({ ...PORTFOLIO, queued: QUEUED });
    expect(screen.getByText("3 practice changes waiting · next fill at the close on 10 Dec")).toBeInTheDocument();
    unmount();
    renderMini({ ...PORTFOLIO, queued: QUEUED }, "hi");
    expect(screen.getByText("3 अभ्यास बदलाव बाक़ी · अगला 10 दिसं के बंद भाव पर")).toBeInTheDocument();
  });
});
