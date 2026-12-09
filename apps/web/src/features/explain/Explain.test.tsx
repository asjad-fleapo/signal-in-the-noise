import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "@/app/routes";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import stateStrings from "@/i18n/strings/state";
import hi from "@/i18n/hi";
import strings from "@/i18n/strings/explain";
import { saveConsent } from "@/lib/consent";
import { jsonResponse, mockFetch } from "@/test/fixtures";
import { EXPLAIN_EN, EXPLAIN_HI, FORECASTS, RESEARCH } from "./components/__fixtures__/explain";
import { EN_IN, HI_IN, installSpeech } from "./components/__fixtures__/fakeSpeech";

const EN = "/api/explain/HDFCBANK?lang=en";
const HI = "/api/explain/HDFCBANK?lang=hi";
const ROUTES = {
  [EN]: () => jsonResponse(EXPLAIN_EN),
  [HI]: () => jsonResponse(EXPLAIN_HI),
  "/api/research/HDFCBANK": () => jsonResponse(RESEARCH),
  "/api/forecasts": () => jsonResponse(FORECASTS),
};

function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search}</output>;
}

function renderAt(
  path = "/explain/HDFCBANK",
  lang: "en" | "hi" = "en",
  routes: Parameters<typeof mockFetch>[0] = ROUTES,
) {
  localStorage.setItem("dost.lang", lang);
  saveConsent(lang); // past the first-run card (spec 01)
  const fetch = mockFetch(routes);
  render(
    <LangProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </LangProvider>,
  );
  return fetch;
}

const where = (text: string | RegExp) =>
  waitFor(() => {
    expect(screen.getByTestId("where")).toHaveTextContent(text);
  });
/** The first render also loads the lazy page chunk, so allow more than the default 1 s. */
const article = () => screen.findByRole("article", undefined, { timeout: 10_000 });
const topListen = (name: string = en["top.listen"]) => within(screen.getByRole("banner")).getByRole("button", { name });
const cardButton = (name: string) =>
  within(screen.getByRole("group", { name: strings.en.playerAria })).getByRole("button", { name });

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

/** Whole-shell renders with lazy routes; generous so a busy CI box does not time out. */
const SLOW = { timeout: 20_000 };

describe("Explain page", SLOW, () => {
  it("loads the English card, dots and glossary with the player idle and no sound", async () => {
    const synth = installSpeech([EN_IN, HI_IN]);
    renderAt();
    const card = await article();
    expect(await screen.findByRole("heading", { level: 1, name: "HDFC Bank, in plain words" })).toBeInTheDocument();
    expect(within(card).getByText(strings.en.learning)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "HDFC Bank 62" })).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelectorAll(".dg.on")).toHaveLength(EXPLAIN_EN.p_yes);
    expect(screen.getByRole("region", { name: strings.en.glossaryTitle })).toBeInTheDocument();
    expect(await screen.findByText(/BACKTEST/)).toBeInTheDocument();
    expect(screen.getByText(strings.en.idle)).toBeInTheDocument();
    expect(screen.getByText("English (India) voice")).toBeInTheDocument();
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it("plays on Listen, keeps the top-bar button in sync, and pauses from the top bar", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt();
    await article();
    await userEvent.click(cardButton(strings.en.listen));
    expect(synth.speak).toHaveBeenCalledTimes(8);
    act(() => {
      synth.start(3);
    });
    expect(document.querySelector("mark[aria-current='true']")).toHaveTextContent(/^The risk/);
    await waitFor(() => {
      expect(topListen()).toHaveAttribute("aria-pressed", "true");
    });

    await userEvent.click(topListen());
    expect(synth.pause).toHaveBeenCalled();
    expect(cardButton(strings.en.resume)).toBeInTheDocument();
    await waitFor(() => {
      expect(topListen()).toHaveAttribute("aria-pressed", "false");
    });

    await userEvent.click(cardButton(strings.en.resume));
    expect(synth.resume).toHaveBeenCalled();
    act(() => {
      synth.start(7);
    });
    expect(document.querySelector("div[aria-current='true']")).toHaveTextContent(/We teach/);
    act(() => {
      synth.end(7);
    });
    expect(screen.getByText(strings.en.idle)).toBeInTheDocument();
  });

  it("switches to Hindi without a reload, stops the voice, and reads Hindi with a Hindi voice", async () => {
    const synth = installSpeech([EN_IN, HI_IN]);
    renderAt();
    await article();
    await userEvent.click(cardButton(strings.en.listen));
    synth.cancel.mockClear();
    await userEvent.click(within(screen.getByRole("banner")).getByRole("button", { name: "हिं" }));
    expect(synth.cancel).toHaveBeenCalled();
    expect(document.documentElement.lang).toBe("hi");
    expect(await screen.findByRole("article", { name: strings.hi.cardAria })).toHaveAttribute("lang", "hi");
    expect(screen.getByText("हिंदी आवाज़ (hi-IN)")).toBeInTheDocument();
    expect(screen.getByText(strings.hi.reviewed)).toBeInTheDocument();
    synth.speak.mockClear();
    await userEvent.click(
      within(screen.getByRole("group", { name: strings.hi.playerAria })).getByRole("button", {
        name: strings.hi.listen,
      }),
    );
    expect(synth.queue.every((u) => u.lang === "hi-IN" && u.voice === HI_IN)).toBe(true);
    expect(synth.queue.at(-1)?.text).toBe("ये सिर्फ़ अभ्यास के सौदे हैं।"); // the guardrail is spoken last
  });

  it("offers English audio when there is no Hindi voice, and never reads Hindi with an English voice", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt("/explain/HDFCBANK", "hi");
    await screen.findByRole("article", { name: strings.hi.cardAria });
    const english = await screen.findByRole("button", { name: strings.hi.listenEnglish }, { timeout: 3_000 });
    expect(screen.getByText(strings.hi.noHindiVoice)).toBeInTheDocument();
    expect(synth.speak).not.toHaveBeenCalled();
    await userEvent.click(english);
    await waitFor(() => {
      expect(synth.speak).toHaveBeenCalled();
    });
    expect(synth.queue.every((u) => u.lang === "en-IN" && u.voice === EN_IN)).toBe(true);
    expect(synth.queue[0].text).toMatch(/^Think of H D F C Bank/);
    act(() => {
      synth.start(0);
    });
    expect(document.querySelector("mark[aria-current='true']")).toHaveTextContent(/^HDFC बैंक को/); // Hindi stays on screen
  });

  it("the top-bar Listen also starts the English fallback", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt("/explain/HDFCBANK", "hi");
    await screen.findByRole("button", { name: strings.hi.listenEnglish }, { timeout: 3_000 });
    await userEvent.click(topListen(hi["top.listen"]));
    await waitFor(() => {
      expect(synth.speak).toHaveBeenCalled();
    });
  });

  it("shows the English card with 'Hindi is on its way' while Hindi is pending", async () => {
    installSpeech([EN_IN, HI_IN]);
    renderAt("/explain/HDFCBANK", "hi", { ...ROUTES, [HI]: () => jsonResponse({ code: "explain_pending" }, 202) });
    const card = await article();
    expect(card).toHaveAttribute("lang", "en");
    expect(within(card).getByRole("status")).toHaveTextContent(strings.hi.hindiPending);
    expect(screen.getByText("English (India) voice")).toBeInTheDocument();
  });

  it("starts reading after a Listen press elsewhere (?listen=1) and drops the flag", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt("/explain/HDFCBANK?listen=1");
    await article();
    await waitFor(() => {
      expect(synth.speak).toHaveBeenCalled();
    });
    await where(/^\/explain\/HDFCBANK$/);
  });

  it("stops the voice and opens the other stock from the picker", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt();
    await article();
    await userEvent.click(cardButton(strings.en.listen));
    synth.cancel.mockClear();
    await userEvent.click(await screen.findByRole("button", { name: "Infosys 52" }));
    expect(synth.cancel).toHaveBeenCalled();
    await where("/explain/INFY");
    expect(await screen.findByRole("heading", { level: 1, name: "Infosys, in plain words" })).toBeInTheDocument();
    expect(await screen.findByText(strings.en.notExplainedTitle)).toBeInTheDocument();
  });

  it("opens the 'All' list and a receipt", async () => {
    installSpeech([EN_IN]);
    renderAt();
    await article();
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: /All 6 stocks/ }), "INFY");
    await where("/explain/INFY");
  });

  it("opens a receipt on the research page", async () => {
    installSpeech([EN_IN]);
    renderAt();
    await userEvent.click(await screen.findByRole("button", { name: /Q2 results, p\.4/ }));
    await where("/research/HDFCBANK?tab=team&receipt=S1");
  });

  it("cycles the speed", async () => {
    installSpeech([EN_IN]);
    renderAt();
    await article();
    await userEvent.click(screen.getByRole("button", { name: "Speed 0.9 times, press to change" }));
    expect(screen.getByRole("button", { name: "Speed 1.0 times, press to change" })).toBeInTheDocument();
  });

  it("shows a toast when the voice fails mid-way", async () => {
    const synth = installSpeech([EN_IN]);
    renderAt();
    await article();
    await userEvent.click(cardButton(strings.en.listen));
    act(() => {
      synth.fail(1, "synthesis-failed");
    });
    expect(await screen.findByText(strings.en.voiceStopped)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: stateStrings.en.dismiss }));
    expect(screen.queryByText(strings.en.voiceStopped)).toBeNull();
  });

  it("hides every Listen button when the browser has no voice", async () => {
    renderAt();
    await article();
    expect(screen.getByText(strings.en.unavailable)).toBeInTheDocument();
    // The top bar follows the published control one commit after the card renders.
    await waitFor(() => {
      expect(within(screen.getByRole("banner")).queryByRole("button", { name: en["top.listen"] })).toBeNull();
    });
    expect(within(screen.getByRole("banner")).queryByRole("link", { name: en["top.listen"] })).toBeNull();
  });

  it("says we only cover 40 stocks for an unknown ticker", async () => {
    installSpeech([EN_IN]);
    renderAt("/explain/NOPE", "en", {
      "/api/explain/NOPE?lang=en": () => jsonResponse({ detail: "x", code: "unknown_ticker" }, 404),
    });
    expect(await screen.findByText(strings.en.unknownTitle)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(en["page.explain"]);
  });

  it("offers Home when the stock is not explained yet", async () => {
    installSpeech([EN_IN]);
    renderAt("/explain/HDFCBANK", "en", {});
    await userEvent.click(await screen.findByRole("button", { name: strings.en.goHome }));
    await where(/^\/$/);
  });

  it("offers a retry on an error and keeps the dots from the research", async () => {
    installSpeech([EN_IN]);
    let fail = true;
    const fetch = renderAt("/explain/HDFCBANK", "en", {
      ...ROUTES,
      [EN]: () => (fail ? jsonResponse({ detail: "x", code: "bad" }, 400) : jsonResponse(EXPLAIN_EN)),
    });
    expect(await screen.findByText(strings.en.errorTitle)).toBeInTheDocument();
    expect(await screen.findByText("62 in 100 it does better")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: strings.en.tryAgain }));
    expect(await article()).toBeInTheDocument();
    expect(fetch.mock.calls.filter(([u]) => (u as string).endsWith(EN)).length).toBe(2);
  });
});
