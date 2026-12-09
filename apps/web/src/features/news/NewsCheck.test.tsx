import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Link, MemoryRouter, Route, Routes, useLocation } from "react-router";
import { type AppState, AppStateContext } from "@/hooks/useAppState";
import { LangProvider } from "@/i18n";
import news from "@/i18n/strings/news";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import type { FeedResponse } from "@/types";
import { FEED_RESPONSE, VERIFIED, feedItem } from "./components/__fixtures__/feed";
import { FEED_PATH } from "./components/feed";
import NewsCheck from "./NewsCheck";

const en = news.en;
const RUNS = "/api/runs?limit=10";

const APP: AppState = {
  offline: false,
  stale: false,
  closed: false,
  staleMinutes: null,
  forced: null,
  retryAt: null,
  retry: () => undefined,
};

function Where() {
  const loc = useLocation();
  return (
    <p data-testid="where">
      {loc.pathname}
      {loc.search}
    </p>
  );
}

function renderNews(path = "/news", app: Partial<AppState> = {}) {
  const [pathname, search = ""] = path.split("?");
  return render(
    <LangProvider>
      <AppStateContext.Provider value={{ ...APP, ...app }}>
        <MemoryRouter initialEntries={[{ pathname, search: search ? `?${search}` : "" }]}>
          <Routes>
            <Route path="/news" element={<NewsCheck />} />
            <Route path="*" element={<Link to="/news">back to news</Link>} />
          </Routes>
          <Where />
        </MemoryRouter>
      </AppStateContext.Provider>
    </LangProvider>,
  );
}

function routes(over: Record<string, () => Response> = {}) {
  return mockFetch({
    [FEED_PATH]: () => jsonResponse(FEED_RESPONSE),
    "/api/shock": () => jsonResponse({ shock_id: "shk_0003", feed_id: "fd_0142" }, 202),
    [RUNS]: () => jsonResponse({ runs: [{ id: 9, kind: "shock", status: "running", shock: { id: "shk_0002" } }] }),
    ...over,
  });
}

const where = () => screen.getByTestId("where").textContent;
const rows = () => screen.queryAllByRole("article");
const filter = (name: RegExp) => screen.getByRole("button", { name });
const addButton = () => screen.getByRole("button", { name: en.addButton });
const dialog = () => screen.getByRole("dialog", { name: en.modalTitle });
const submitButton = () => within(dialog()).getByRole("button", { name: en.submit });
const posts = (fetch: ReturnType<typeof mockFetch>) =>
  (fetch.mock.calls as unknown as [RequestInfo, RequestInit | undefined][])
    .filter(([, init]) => init?.method === "POST")
    .map(([, init]) => init?.body as FormData);

function pdf(bytes: number, name = "note.pdf", type = "application/pdf") {
  const f = new File(["x"], name, { type });
  Object.defineProperty(f, "size", { value: bytes });
  return f;
}

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  // The shell's #overlay exists before any page renders; dialogs portal into it.
  const overlay = document.createElement("div");
  overlay.id = "overlay";
  document.body.append(overlay);
});
afterEach(() => {
  vi.unstubAllGlobals();
  document.getElementById("overlay")?.remove();
});

describe("News check list (frame 08)", () => {
  it("shows the title, the counts from the API, every row in verdict order, and the ladder", async () => {
    routes();
    renderNews();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Is this news real?");
    expect(await screen.findAllByRole("article")).toHaveLength(6);
    expect(filter(/^All, 6 items/)).toHaveAttribute("aria-pressed", "true");
    expect(filter(/^Checked & true, 2 items/)).toHaveAttribute("aria-pressed", "false");
    expect(filter(/^Not confirmed yet, 1 items/)).toBeInTheDocument();
    expect(filter(/^Fake or hype, 2 items/)).toBeInTheDocument();
    expect(filter(/^Trick, 1 items/)).toBeInTheDocument();
    expect(screen.getByText("Kept out of research: 2 fake · 1 trick · 1 waiting")).toBeInTheDocument();
    expect(rows().map((r) => r.getAttribute("aria-label")?.split(":")[0])).toEqual([
      "Checked & true",
      "Checked & true",
      "Not confirmed yet",
      "Fake or hype",
      "Fake or hype",
      "Trick hidden in document",
    ]);
    expect(screen.getByRole("region", { name: en.listAria })).toContainElement(rows()[0]);
    const ladder = screen.getByRole("region", { name: en.ladderTitle });
    expect(within(ladder).getAllByRole("listitem")).toHaveLength(4);
    expect(ladder).toHaveTextContent(`${en.ladder1}${en.ladder1Q}`);
  });

  it("shows skeleton rows and '…' counts while loading", () => {
    routes();
    renderNews("/news", { forced: "loading" });
    expect(screen.getByRole("status", { name: en.loadingAria })).toBeInTheDocument();
    expect(filter(/^All/)).toHaveTextContent("…");
    expect(screen.getByRole("region", { name: en.ladderTitle })).toBeInTheDocument();
  });

  it("a filter sets ?trust= and leaves only that group; All clears it", async () => {
    routes();
    const user = userEvent.setup();
    renderNews();
    await screen.findAllByRole("article");
    await user.click(filter(/^Fake or hype/));
    expect(where()).toBe("/news?trust=rejected");
    expect(rows()).toHaveLength(2);
    expect(filter(/^Fake or hype/)).toHaveAttribute("aria-pressed", "true");
    await user.click(filter(/^All/));
    expect(where()).toBe("/news");
    expect(rows()).toHaveLength(6);
  });

  it("keeps the filter from the URL on a reload, and ignores an unknown one", async () => {
    routes();
    renderNews("/news?trust=injection");
    await waitFor(() => {
      expect(rows()).toHaveLength(1);
    });
    expect(filter(/^Trick/)).toHaveAttribute("aria-pressed", "true");
  });

  it("an unknown ?trust= shows everything", async () => {
    routes();
    renderNews("/news?trust=bogus");
    expect(await screen.findAllByRole("article")).toHaveLength(6);
    expect(filter(/^All/)).toHaveAttribute("aria-pressed", "true");
  });

  it("?ticker= narrows the list and the counts, and can be cleared", async () => {
    routes();
    const user = userEvent.setup();
    renderNews("/news?ticker=tcs");
    await waitFor(() => {
      expect(rows()).toHaveLength(2);
    });
    expect(screen.getByText("Only items about TCS", { exact: false })).toBeInTheDocument();
    expect(filter(/^All, 2 items/)).toBeInTheDocument();
    expect(filter(/^Trick, 1 items/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: en.clearTicker }));
    expect(where()).toBe("/news");
    expect(rows()).toHaveLength(6);
  });

  it("an empty group says so and 'Show all' clears the filter", async () => {
    routes({ [FEED_PATH]: () => jsonResponse({ ...FEED_RESPONSE, items: [VERIFIED] }) });
    const user = userEvent.setup();
    renderNews("/news?trust=rejected");
    expect(await screen.findByText(en.emptyFiltered)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: en.showAll }));
    expect(where()).toBe("/news");
    expect(rows()).toHaveLength(1);
  });

  it("an empty feed invites a first item", async () => {
    const empty: FeedResponse = {
      items: [],
      counts: { verified: 0, unverified: 0, rejected: 0, injection: 0 },
      caught_today: 0,
    };
    routes({ [FEED_PATH]: () => jsonResponse(empty) });
    const user = userEvent.setup();
    renderNews();
    expect(await screen.findByText(en.emptyAll)).toBeInTheDocument();
    const buttons = screen.getAllByRole("button", { name: en.addButton });
    await user.click(buttons[buttons.length - 1]);
    expect(where()).toBe("/news?add=1");
  });

  it("?state=empty in dev forces the empty card", async () => {
    routes();
    renderNews("/news", { forced: "empty" });
    expect(await screen.findByText(en.emptyAll)).toBeInTheDocument();
    expect(filter(/^All, 0 items/)).toBeInTheDocument();
  });

  it("with the API down shows the error card (ladder still there) and 'Try again' refetches", async () => {
    let up = false;
    const fetch = routes({
      [FEED_PATH]: () => (up ? jsonResponse(FEED_RESPONSE) : jsonResponse({ detail: "down", code: "internal" }, 500)),
    });
    const user = userEvent.setup();
    renderNews();
    expect(await screen.findByText(en.error)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: en.ladderTitle })).toBeInTheDocument();
    expect(filter(/^All$/)).toHaveTextContent("…");
    up = true;
    await user.click(screen.getByRole("button", { name: en.tryAgain }));
    expect(await screen.findAllByRole("article")).toHaveLength(6);
    expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("?state=error in dev forces the error card", () => {
    routes();
    renderNews("/news", { forced: "error" });
    expect(screen.getByText(en.error)).toBeInTheDocument();
  });

  it("when a refetch fails, keeps the last list and shows the error above it", async () => {
    let up = true;
    routes({
      [FEED_PATH]: () => (up ? jsonResponse(FEED_RESPONSE) : jsonResponse({ detail: "bad", code: "bad_request" }, 400)),
    });
    renderNews();
    await screen.findAllByRole("article");
    up = false;
    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    expect(await screen.findByText(en.error)).toBeInTheDocument();
    expect(rows()).toHaveLength(6);
  });

  it("refetches when the window regains focus, so a new row appears without a reload", async () => {
    let feed = FEED_RESPONSE;
    routes({ [FEED_PATH]: () => jsonResponse(feed) });
    renderNews();
    expect(await screen.findAllByRole("article")).toHaveLength(6);
    feed = {
      ...FEED_RESPONSE,
      items: [
        ...FEED_RESPONSE.items,
        feedItem({ id: "fd_0142", title: "Fresh one", trust: "rejected", used_in_research: false }),
      ],
      counts: { ...FEED_RESPONSE.counts, rejected: 3 },
    };
    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    await waitFor(() => {
      expect(rows()).toHaveLength(7);
    });
    expect(filter(/^Fake or hype, 3 items/)).toBeInTheDocument();
  });

  it("after a shock, coming back to /news shows the new row", async () => {
    let feed = FEED_RESPONSE;
    routes({ [FEED_PATH]: () => jsonResponse(feed) });
    const user = userEvent.setup();
    renderNews("/news?add=1");
    await screen.findAllByRole("article");
    await user.type(screen.getByLabelText("What does it say?"), "Reliance chairman arrested in fraud");
    await user.click(submitButton());
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    feed = { ...FEED_RESPONSE, items: [...FEED_RESPONSE.items, feedItem({ id: "fd_0142", title: "From the shock" })] };
    await user.click(screen.getByRole("link", { name: "back to news" }));
    await waitFor(() => {
      expect(rows()).toHaveLength(7);
    });
    expect(screen.getByRole("heading", { level: 3, name: "From the shock" })).toBeInTheDocument();
  });

  it("speaks Hindi: title, button, filters and ladder", async () => {
    localStorage.setItem("dost.lang", "hi");
    routes();
    renderNews();
    await screen.findAllByRole("article");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("क्या यह ख़बर सच है?");
    expect(screen.getByRole("button", { name: news.hi.addButton })).toBeInTheDocument();
    expect(filter(new RegExp(`^${news.hi.filterRejected}`))).toBeInTheDocument();
    expect(screen.getByRole("region", { name: news.hi.ladderTitle })).toHaveTextContent(news.hi.ladder4);
  });
});

describe("Add-item modal (frame 09)", () => {
  async function openModal() {
    routes();
    const user = userEvent.setup();
    renderNews();
    await screen.findAllByRole("article");
    await user.click(addButton());
    expect(where()).toBe("/news?add=1");
    return user;
  }

  it("opens at ?add=1 with focus in the text box, the note and an empty-disabled button", async () => {
    await openModal();
    const d = dialog();
    expect(d).toHaveAttribute("aria-modal", "true");
    await waitFor(() => {
      expect(screen.getByLabelText("What does it say?")).toHaveFocus();
    });
    expect(d).toHaveTextContent(en.note);
    expect(d).toHaveTextContent(en.modalHelper);
    expect(submitButton()).toBeDisabled();
  });

  it("8 characters enable submit; 7 do not", async () => {
    const user = await openModal();
    const box = screen.getByLabelText("What does it say?");
    await user.type(box, "1234567");
    expect(submitButton()).toBeDisabled();
    await user.type(box, "8");
    expect(submitButton()).toBeEnabled();
  });

  it("shows the note in all three modes", async () => {
    const user = await openModal();
    for (const mode of ["Link", "PDF", "Paste"]) {
      await user.click(within(dialog()).getByRole("button", { name: new RegExp(mode) }));
      expect(dialog()).toHaveTextContent(en.note);
    }
  });

  it.each([
    ["Escape", async (user: ReturnType<typeof userEvent.setup>) => user.keyboard("{Escape}")],
    [
      "Cancel",
      async (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole("button", { name: en.cancel })),
    ],
    [
      "the close button",
      async (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole("button", { name: "Close" })),
    ],
    [
      "a scrim click",
      async () => {
        const scrim = document.querySelector(".scrim");
        if (scrim) fireEvent.click(scrim);
        return Promise.resolve();
      },
    ],
  ])("%s returns to /news with focus on the page button", async (_name, close) => {
    const user = await openModal();
    await close(user);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(where()).toBe("/news");
    expect(addButton()).toHaveFocus();
  });

  it("opened from a direct link, closing still focuses the page button", async () => {
    routes();
    const user = userEvent.setup();
    renderNews("/news?add=1&trust=rejected");
    expect(dialog()).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(where()).toBe("/news?trust=rejected");
    expect(addButton()).toHaveFocus();
  });

  it("Tab never leaves the modal", async () => {
    const user = await openModal();
    await user.type(screen.getByLabelText("What does it say?"), "Something to check");
    for (let i = 0; i < 15; i++) {
      await user.tab();
      expect(dialog()).toContainElement(document.activeElement as HTMLElement);
    }
  });

  it("sends one multipart POST with text and claimed_source, then goes to the live check", async () => {
    const fetch = routes();
    const user = userEvent.setup();
    renderNews("/news?add=1");
    await user.type(screen.getByLabelText("What does it say?"), "RBI hikes repo rate by 25 bps");
    await user.type(screen.getByLabelText(en.sourceLabel), "  rbi.org.in  ");
    await user.click(submitButton());
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    const sent = posts(fetch);
    expect(sent).toHaveLength(1);
    expect(sent[0]).toBeInstanceOf(FormData);
    expect(sent[0].get("text")).toBe("RBI hikes repo rate by 25 bps");
    expect(sent[0].get("claimed_source")).toBe("rbi.org.in");
    expect(sent[0].get("preset")).toBeNull();
  });

  it("a link is sent as url, with no claimed source when the field is blank", async () => {
    const fetch = routes();
    const user = userEvent.setup();
    renderNews("/news?add=1");
    await user.click(within(dialog()).getByRole("button", { name: /Link/ }));
    await user.type(screen.getByLabelText("The link"), "https://example.com/news");
    await user.click(submitButton());
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0003");
    });
    expect(posts(fetch)[0].get("url")).toBe("https://example.com/news");
    expect(posts(fetch)[0].has("claimed_source")).toBe(false);
  });

  it("Ctrl+Enter submits once; a second press while sending does nothing", async () => {
    let release: (r: Response) => void = () => undefined;
    const fetch = routes({
      "/api/shock": () => jsonResponse({}, 202),
    });
    fetch.mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/shock")) return new Promise<Response>((r) => (release = r));
      return Promise.resolve(jsonResponse(FEED_RESPONSE));
    });
    const user = userEvent.setup();
    renderNews("/news?add=1");
    const box = screen.getByLabelText("What does it say?");
    await user.type(box, "Something worth a check");
    await user.keyboard("{Control>}{Enter}{/Control}");
    expect(await within(dialog()).findByRole("button", { name: en.sending })).toBeDisabled();
    expect(box).toBeDisabled();
    await user.keyboard("{Control>}{Enter}{/Control}");
    expect(posts(fetch)).toHaveLength(1);
    await act(async () => {
      release(jsonResponse({ shock_id: "shk_0004", feed_id: "fd_1" }, 202));
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(where()).toBe("/shock/shk_0004");
    });
  });

  it("409: says a check is running, links to it, and keeps the form filled", async () => {
    routes({ "/api/shock": () => jsonResponse({ code: "shock_in_progress", detail: "busy" }, 409) });
    const user = userEvent.setup();
    renderNews("/news?add=1");
    const box = screen.getByLabelText("What does it say?");
    await user.type(box, "Another forward to check");
    await user.click(submitButton());
    expect(await within(dialog()).findByText(en.busy, { exact: false })).toBeInTheDocument();
    expect(await within(dialog()).findByRole("link", { name: en.watchIt })).toHaveAttribute("href", "/shock/shk_0002");
    expect(box).toHaveValue("Another forward to check");
    expect(submitButton()).toBeEnabled();
    await user.type(box, "!");
    expect(within(dialog()).queryByText(en.busy, { exact: false })).toBeNull();
  });

  it.each([
    [{ code: "file_too_large", detail: "x" }, 413, "PDFs up to 5 MB only."],
    [{ code: "unsupported_file", detail: "x" }, 415, "Only PDF files."],
    [{ code: "internal", detail: "x" }, 500, en.sendFailed],
  ])("server refusal %o shows a plain message and keeps the form", async (body, status, words) => {
    routes({ "/api/shock": () => jsonResponse(body, status) });
    const user = userEvent.setup();
    renderNews("/news?add=1");
    await user.type(screen.getByLabelText("What does it say?"), "Something to check");
    await user.click(submitButton());
    expect(await within(dialog()).findByText(words)).toBeInTheDocument();
    expect(where()).toBe("/news?add=1");
  });

  it("a 6 MB PDF is refused on pick and nothing is sent; a 1 MB PDF is sent as file", async () => {
    const fetch = routes();
    const user = userEvent.setup({ applyAccept: false });
    renderNews("/news?add=1");
    await user.click(within(dialog()).getByRole("button", { name: /PDF/ }));
    const input = dialog().querySelector<HTMLInputElement>("input[type=file]");
    if (!input) throw new Error("no file input");
    await user.upload(input, pdf(6 * 1024 * 1024));
    expect(within(dialog()).getByText("PDFs up to 5 MB only.")).toBeInTheDocument();
    expect(submitButton()).toBeDisabled();
    expect(posts(fetch)).toHaveLength(0);

    await user.upload(input, pdf(1024 * 1024, "photo.png", "image/png"));
    expect(within(dialog()).getByText("Only PDF files.")).toBeInTheDocument();
    expect(submitButton()).toBeDisabled();

    await user.upload(input, pdf(1024 * 1024));
    expect(submitButton()).toBeEnabled();
    await user.click(submitButton());
    await waitFor(() => {
      expect(posts(fetch)).toHaveLength(1);
    });
    expect(posts(fetch)[0].get("file")).toBeInstanceOf(File);
  });

  it("offline: the button stays disabled with a plain message", async () => {
    routes();
    const user = userEvent.setup();
    renderNews("/news?add=1", { offline: true });
    await user.type(screen.getByLabelText("What does it say?"), "Something to check");
    expect(submitButton()).toBeDisabled();
    expect(dialog()).toHaveTextContent(en.offline);
  });

  it("speaks Hindi: title, labels, note and both buttons", () => {
    localStorage.setItem("dost.lang", "hi");
    routes();
    renderNews("/news?add=1");
    const d = screen.getByRole("dialog", { name: news.hi.modalTitle });
    expect(d).toHaveTextContent(news.hi.note);
    expect(d).toHaveTextContent(news.hi.sourceLabel);
    expect(within(d).getByRole("button", { name: news.hi.cancel })).toBeInTheDocument();
    expect(within(d).getByRole("button", { name: news.hi.submit })).toBeInTheDocument();
  });
});
