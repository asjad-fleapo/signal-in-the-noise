/** Render the real routes at a Research URL, with fetch stubbed and the first-run card already accepted. */
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import { saveConsent } from "@/lib/consent";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import { BOOK, CALIBRATION, RESEARCH } from "./research";
import Where from "./Where";

export const DOC = "/api/research/HDFCBANK";

export const ROUTES: Parameters<typeof mockFetch>[0] = {
  [DOC]: () => jsonResponse(RESEARCH),
  "/api/portfolio": () => jsonResponse(BOOK),
  "/api/calibration/backtest": () => jsonResponse(CALIBRATION),
};

export function renderResearch(path = "/research/HDFCBANK", routes = ROUTES, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang);
  const fetch = mockFetch(routes);
  const view = render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return { fetch, view };
}

/** Wait for the URL to match. */
export const where = (text: string | RegExp) =>
  waitFor(() => {
    expect(screen.getByTestId("where")).toHaveTextContent(text);
  });

/** The first render also loads the lazy page chunk, so allow more than the default 1 s. */
export const ready = (name = "HDFC Bank") => screen.findByRole("heading", { level: 1, name }, { timeout: 10_000 });

/** How many times `path` was fetched. */
export const calls = (fetch: ReturnType<typeof mockFetch>, path: string) =>
  fetch.mock.calls.filter(([input]) => urlOf(input).endsWith(path)).length;

/** The URL of a fetch call's first argument. */
export const urlOf = (input: RequestInfo | URL) =>
  typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
