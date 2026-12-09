import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import strings from "@/i18n/strings/sources";
import stateStrings from "@/i18n/strings/state";
import { saveConsent } from "@/lib/consent";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { SourceView } from "@/types";
import { S1_QUOTE, S2_QUOTE, SHA, sourceView } from "./components/__fixtures__/source";

const S = strings.en;
const PATH = "/api/sources/src_hdfcbank_q2fy27";
const URL_S1 = "/sources/src_hdfcbank_q2fy27?ticker=HDFCBANK&receipt=S1";

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search + loc.hash}</output>;
}

function renderAt(
  path: string | string[],
  body: SourceView | (() => Response) = sourceView(),
  lang: "en" | "hi" = "en",
) {
  const entries = Array.isArray(path) ? path : [path];
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang);
  const fetch = mockFetch({ [PATH]: typeof body === "function" ? body : () => jsonResponse(body) });
  render(
    <LangProvider>
      <MemoryRouter initialEntries={entries} initialIndex={entries.length - 1}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return fetch;
}

/** The first render also loads the lazy page chunk, so allow more than the default 1 s. */
const loaded = () =>
  screen.findByRole("heading", { level: 1, name: "HDFC Bank, Q2 FY27 results" }, { timeout: 10_000 });
const where = () => screen.getByTestId("where").textContent;
/** Narrow a query result to a value, failing the test when it is missing. */
function own<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) throw new Error("missing in the test fixture or the DOM");
  return value;
}
const marks = () => [...document.querySelectorAll("mark")];

const scrollIntoView = vi.fn();
beforeEach(() => {
  Element.prototype.scrollIntoView = scrollIntoView;
  sessionStorage.clear();
});
afterEach(() => {
  vi.unstubAllGlobals();
  scrollIntoView.mockClear();
});

// The first test also loads the lazy page chunk; under coverage on a busy machine that alone can pass
// Vitest's 5 s default, so each test gets room to match the 10 s `loaded()` wait.
describe("SourceViewer", { timeout: 20_000 }, () => {
  it("lands on the cited passage: ringed, solid tag, focused and scrolled into view", async () => {
    renderAt(URL_S1);
    await loaded();
    const [s1, s2] = marks();
    expect(s1).toHaveTextContent(S1_QUOTE);
    expect(s1.textContent).toBe(S1_QUOTE);
    expect(s1).toHaveClass("hl", "focus");
    expect(s2.textContent).toBe(S2_QUOTE);
    expect(s2).not.toHaveClass("focus");
    await waitFor(() => {
      expect(document.activeElement).toBe(s1);
    });
    expect(scrollIntoView).toHaveBeenCalledWith({ block: "center", behavior: "smooth" });
    expect(screen.getByRole("button", { name: "Receipt S1" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Receipt S2" })).toHaveAttribute("aria-pressed", "false");
    // The text after the quote stays outside the mark, on the same paragraph.
    expect(s1.parentElement).toHaveTextContent("On interest-earning assets, the core net interest margin was 3.63%.");
  });

  it("renders each page as an article with a heading and block headings as h3", async () => {
    renderAt(URL_S1);
    await loaded();
    const page4 = screen.getByRole("article", { name: "Page 4" });
    expect(within(page4).getByRole("heading", { level: 2, name: "Page 4" })).toBeInTheDocument();
    expect(
      within(page4).getByRole("heading", { level: 3, name: "Net interest income and margin" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(5);
    expect(screen.getByRole("region", { name: S.deskAria })).toHaveAttribute("tabindex", "0");
  });

  it("reads Page N of M, dots the cited pages and steps through highlights", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    expect(screen.getByText("Page 4 of 18")).toBeInTheDocument();
    const strip = screen.getByRole("group", { name: "Pages. Pages 4 and 7 have highlights" });
    const tickButtons = within(strip).getAllByRole("button");
    expect(tickButtons.map((b) => b.getAttribute("aria-label"))).toEqual([
      "Page 4, holds receipt S1",
      "Page 7, holds receipt S2",
    ]);
    expect(tickButtons[0]).toHaveAttribute("aria-current", "page");
    expect(strip).toHaveTextContent("123456789101112131415161718");

    const prev = screen.getByRole("button", { name: S.prevHighlight });
    const next = screen.getByRole("button", { name: S.nextHighlight });
    expect(screen.getByText("Highlight 1 of 2")).toBeInTheDocument();
    expect(prev).toBeDisabled();

    await user.click(next);
    expect(screen.getByText("Highlight 2 of 2")).toBeInTheDocument();
    expect(screen.getByText("Page 7 of 18")).toBeInTheDocument();
    expect(where()).toContain("receipt=S2");
    expect(next).toBeDisabled(); // no wrap-around
    expect(marks()[1]).toHaveClass("focus");

    await user.click(prev);
    expect(screen.getByText("Highlight 1 of 2")).toBeInTheDocument();
    expect(where()).toContain("receipt=S1");

    await user.click(screen.getByRole("button", { name: "Page 7, holds receipt S2" }));
    expect(where()).toContain("receipt=S2");
    await user.click(screen.getByRole("button", { name: "Receipt S1" }));
    expect(where()).toContain("receipt=S1");
  });

  it("steps with j / k and n / p, but not while typing or with a modifier", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    await user.keyboard("j");
    expect(where()).toContain("receipt=S2");
    await user.keyboard("k");
    expect(where()).toContain("receipt=S1");
    await user.keyboard("n");
    expect(where()).toContain("receipt=S2");
    await user.keyboard("p");
    expect(where()).toContain("receipt=S1");
    await user.keyboard("{Control>}j{/Control}");
    expect(where()).toContain("receipt=S1");
    await user.keyboard("k"); // already first: stays
    expect(where()).toContain("receipt=S1");

    const field = document.createElement("input");
    document.body.append(field);
    field.focus();
    await user.keyboard("j");
    expect(where()).toContain("receipt=S1");
    field.remove();
  });

  it("focuses the first highlight when the receipt is missing or unknown", async () => {
    renderAt("/sources/src_hdfcbank_q2fy27?receipt=S9");
    await loaded();
    expect(marks()[0]).toHaveClass("focus");
    expect(screen.getByText("Highlight 1 of 2")).toBeInTheDocument();
  });

  it("shows the meta card: publisher, date, pages, IST fetch time and a short fingerprint", async () => {
    renderAt(URL_S1);
    await loaded();
    const meta = own(screen.getByRole("heading", { name: S.metaTitle }).closest("section"));
    expect(within(meta).getByText("Checked & true")).toBeInTheDocument();
    expect(meta).toHaveTextContent("Why we trust it: official source.");
    expect(meta).toHaveTextContent("HDFC Bank Ltd, via NSE filings");
    expect(meta).toHaveTextContent("18 Oct 2026");
    expect(meta).toHaveTextContent("18 · highlights on 4 and 7");
    expect(meta).toHaveTextContent("9 Dec 2026, 15:24 IST");
    expect(meta).toHaveTextContent("sha256 9f2c41e7…b3a0d85c");
  });

  it("copies the full 64-character fingerprint and says so", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await user.click(screen.getByRole("button", { name: S.copy }));
    expect(writeText).toHaveBeenCalledWith(SHA);
    expect(SHA).toHaveLength(64);
    expect(await screen.findByText(S.copied)).toBeInTheDocument();
  });

  it("says when the copy fails", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    const writeText = vi.fn(() => Promise.reject(new Error("denied")));
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await user.click(screen.getByRole("button", { name: S.copy }));
    expect(await screen.findByText(S.copyFailed)).toBeInTheDocument();
    const toast = own(screen.getByText(S.copyFailed).closest<HTMLElement>("[role=status]"));
    await user.click(within(toast).getByRole("button", { name: stateStrings.en.dismiss }));
    expect(screen.queryByText(S.copyFailed)).not.toBeInTheDocument();
  });

  it("lists the claims for the focused receipt, links each to its claim and switches receipts", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    const card = () => own(screen.getByRole("heading", { name: /^Used in/ }).closest("section"));
    expect(within(card()).getByRole("heading")).toHaveTextContent("Used in 3 answers");
    expect(card()).toHaveTextContent("S1 · page 4");
    const links = within(card()).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "/research/HDFCBANK?tab=team#c_01",
      "/research/HDFCBANK?tab=team#c_05",
      "/research/HDFCBANK?tab=team#c_07",
      "/research/HDFCBANK?tab=team",
    ]);
    expect(card()).toHaveTextContent("HDFCBANK · Research found");
    expect(card()).toHaveTextContent("HDFCBANK · Bull said");
    expect(card()).toHaveTextContent("HDFCBANK · Bear said");
    expect(within(card()).getAllByText("Checked")).toHaveLength(3);

    await user.click(within(card()).getByRole("button", { name: "S2 · page 7: 2 more" }));
    expect(where()).toContain("receipt=S2");
    expect(within(card()).getByRole("heading")).toHaveTextContent("Used in 2 answers");
    expect(card()).toHaveTextContent("Skeptic said");
    expect(card()).toHaveTextContent("Judge said");
    expect(within(card()).getByRole("button", { name: "S1 · page 4: 3 more" })).toBeInTheDocument();

    await user.click(within(card()).getByRole("link", { name: /Bad loans fell/ }));
    await waitFor(() => {
      expect(where()).toBe("/research/HDFCBANK?tab=team#c_08");
    });
  });

  it("summarises how every claim on this document was judged", async () => {
    renderAt(URL_S1, sourceView({ support: { total: 5, supported: 3, reworded: 1, opinion: 0, cut: 1 } }));
    await loaded();
    const card = own(screen.getByRole("heading", { name: S.summaryTitle }).closest("section"));
    expect(card).toHaveTextContent("5 claims lean on this document. Each was re-read.");
    expect(within(card).getByRole("img", { name: "3 of 5 claims checked" })).toBeInTheDocument();
    expect(card).toHaveTextContent("3 Checked");
    expect(card).toHaveTextContent("1 Reworded");
    expect(card).toHaveTextContent("1 Cut, no source");
    expect(card).not.toHaveTextContent("Opinion");
    const widths = [...card.querySelectorAll<HTMLElement>("[role=img] span")].map((s) => s.style.width);
    expect(widths).toEqual(["60%", "20%", "20%"]);
  });

  it("uses singular copy for one answer and one claim", async () => {
    const v = sourceView();
    renderAt(
      URL_S1,
      sourceView({
        used_in: v.used_in.slice(0, 1),
        support: { total: 1, supported: 1, reworded: 0, opinion: 0, cut: 0 },
      }),
    );
    await loaded();
    expect(screen.getByRole("heading", { name: S.usedInOne })).toBeInTheDocument();
    expect(screen.getByText(S.summaryLineOne)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "S2 · page 7: 0 more" })).toBeInTheDocument();
  });

  it("opens the original in a new tab without opener or referrer", async () => {
    renderAt(URL_S1);
    await loaded();
    const link = screen.getByRole("link", { name: /Open original on nseindia.com/ });
    expect(link).toHaveAttribute("href", "https://www.nseindia.com/companies-listing/hdfcbank-q2fy27.pdf");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("hides the open-original button when there is no URL or it is not http(s)", async () => {
    const base = sourceView();
    renderAt(URL_S1, sourceView({ source: { ...base.source, url: "javascript:alert(1)" } }));
    await loaded();
    expect(screen.queryByRole("link", { name: /Open original/ })).not.toBeInTheDocument();
  });

  it("renders document text as plain characters, never as HTML", async () => {
    const evil = 'Profit <b>rose</b> <script>window.__pwned = 1</script><img src=x onerror="alert(1)">';
    const base = sourceView();
    const view = sourceView({
      source: { ...base.source, title: "<i>Title</i>", publisher: "<b>Pub</b>", trust_reason: "<u>why</u>" },
      pages: [
        {
          page: 4,
          blocks: [
            { passage_id: "x", kind: "para", text: evil, cited: true, quote_start: 0, quote_end: 21, labels: ["S1"] },
            { passage_id: null, kind: "heading", text: "<h1>Heading</h1>", cited: false },
          ],
        },
      ],
      used_in: [{ ...own(base.used_in.at(0)), claim_text: "<em>claim</em>" }],
    });
    renderAt("/sources/src_hdfcbank_q2fy27?receipt=S1", view);
    expect(
      await screen.findByRole("heading", { level: 1, name: "<i>Title</i>" }, { timeout: 10_000 }),
    ).toBeInTheDocument();
    const desk = screen.getByRole("region", { name: S.deskAria });
    for (const tag of ["b", "script", "img", "i", "u", "em"]) {
      expect(document.querySelector(`main ${tag}`)).toBeNull();
    }
    expect(desk.querySelectorAll("h1")).toHaveLength(0);
    expect(marks()[0]?.textContent).toBe("Profit <b>rose</b> <s");
    expect(desk).toHaveTextContent('<script>window.__pwned = 1</script><img src=x onerror="alert(1)">');
    expect(screen.getByText("<h1>Heading</h1>")).toBeInTheDocument();
    expect(screen.getByText("<em>claim</em>")).toBeInTheDocument();
    expect((window as { __pwned?: number }).__pwned).toBeUndefined();
  });

  it("shows only the meta card for a quarantined document", async () => {
    const base = sourceView();
    renderAt(
      URL_S1,
      sourceView({ source: { ...base.source, trust: "injection", trust_reason: "hidden instructions" } }),
    );
    await loaded();
    expect(screen.getByText(S.hidden)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: S.hiddenLink })).toHaveAttribute("href", "/news");
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    expect(document.querySelector("mark")).toBeNull();
    expect(screen.getByText(/Why we flagged it:/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: S.summaryTitle })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /^Used in/ })).not.toBeInTheDocument();
  });

  it("handles a document with no back-links and no highlights", async () => {
    const base = sourceView();
    renderAt(
      "/sources/src_hdfcbank_q2fy27",
      sourceView({
        source: { ...base.source, pages: null, kind: "rbi" },
        pages: [{ page: 1, blocks: [{ passage_id: null, kind: "para", text: "A web page.", cited: false }] }],
        used_in: [],
        support: { total: 0, supported: 0, reworded: 0, opinion: 0, cut: 0 },
      }),
    );
    await loaded();
    expect(screen.getByText(S.usedInNone)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: S.summaryTitle })).not.toBeInTheDocument();
    expect(screen.getByText(S.noHighlights)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: S.nextHighlight })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: /^Pages/ })).not.toBeInTheDocument();
    expect(screen.getByRole("article", { name: S.webPage })).toBeInTheDocument();
    expect(screen.getByText("Source · RBI release")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: S.seeResearch })).not.toBeInTheDocument();
  });

  it("shows the not-found card for a malformed id without calling the API", async () => {
    const user = userEvent.setup();
    const fetch = renderAt("/sources/..%2Fetc%2Fpasswd");
    expect(await screen.findByText(S.notFoundTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(en["page.source"]);
    expect(fetch.mock.calls.some(([u]) => JSON.stringify(u).includes("/api/sources"))).toBe(false);
    const [headerBack, cardBack] = screen.getAllByRole("button", { name: S.backResearch });
    expect(headerBack).toHaveClass("rounded-full");
    await user.click(own(cardBack));
    await waitFor(() => {
      expect(where()).toBe("/research/HDFCBANK"); // /research redirects to the default ticker
    });
  });

  it("shows the not-found card for an unknown id", async () => {
    renderAt("/sources/src_made_up", () => jsonResponse({ detail: "No such source", code: "unknown_source" }, 404));
    expect(await screen.findByText(S.notFoundTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    expect(screen.getByText(S.notFoundBody)).toBeInTheDocument();
  });

  it("shows the error card when the API is down and retries", async () => {
    const user = userEvent.setup();
    let fail = true;
    renderAt(URL_S1, () =>
      fail ? jsonResponse({ detail: "down", code: "internal" }, 500) : jsonResponse(sourceView()),
    );
    expect(await screen.findByText(S.errorTitle, undefined, { timeout: 10_000 })).toBeInTheDocument();
    fail = false;
    await user.click(screen.getByRole("button", { name: S.tryAgain }));
    await loaded();
  });

  it("shows a loading layout until the document arrives", async () => {
    let resolve: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) =>
        (input instanceof Request ? input.url : input.toString()).includes("/api/sources/")
          ? new Promise<Response>((r) => {
              resolve = r;
            })
          : Promise.resolve(jsonResponse({ detail: "nf", code: "not_found" }, 404)),
      ),
    );
    localStorage.setItem("dost.lang", "en");
    saveConsent("en");
    render(
      <LangProvider>
        <MemoryRouter initialEntries={[URL_S1]}>
          <AppRoutes />
        </MemoryRouter>
      </LangProvider>,
    );
    expect(await screen.findByText(S.loading, undefined, { timeout: 10_000 })).toBeInTheDocument();
    await act(async () => {
      resolve(jsonResponse(sourceView()));
      await Promise.resolve();
    });
    await loaded();
  });

  it("goes back in history when there is some, else to the research page", async () => {
    const user = userEvent.setup();
    renderAt(URL_S1);
    await loaded();
    await user.click(screen.getByRole("button", { name: "Back to HDFCBANK research" }));
    expect(where()).toBe("/research/HDFCBANK?tab=team");
  });

  it("uses history back when the viewer was opened from another screen", async () => {
    const user = userEvent.setup();
    renderAt(["/research/TCS?tab=verdict", URL_S1]);
    await loaded();
    await user.click(screen.getByRole("button", { name: "Back to HDFCBANK research" }));
    expect(where()).toBe("/research/TCS?tab=verdict");
  });

  it("speaks Hindi around the untranslated document", async () => {
    renderAt(URL_S1, sourceView(), "hi");
    await loaded();
    const H = strings.hi;
    expect(screen.getByText("पेज 18 में से 4")).toBeInTheDocument();
    expect(screen.getByText("हाइलाइट 2 में से 1")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: H.metaTitle })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "3 जवाबों में इस्तेमाल" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: H.copy })).toBeInTheDocument();
    expect(marks()[0]?.textContent).toBe(S1_QUOTE);
  });
});
