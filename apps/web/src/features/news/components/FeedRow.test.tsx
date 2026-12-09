import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router";
import { LangProvider } from "@/i18n";
import news from "@/i18n/strings/news";
import type { FeedItem } from "@/types";
import { FAKE, FILING, HYPE, RUMOUR, TRICK, VERIFIED, feedItem } from "./__fixtures__/feed";
import FeedRow from "./FeedRow";

const en = news.en;
const NOW = new Date("2026-12-04T12:00:00+05:30");

function row(item: FeedItem) {
  render(
    <LangProvider>
      <MemoryRouter>
        <FeedRow item={item} now={NOW} />
      </MemoryRouter>
    </LangProvider>,
  );
  return screen.getByRole("article");
}

beforeEach(() => {
  localStorage.clear();
});

describe("FeedRow", () => {
  it("verified: badge, today's time and origin, linked domain, reason, checks, tickers and 'Used in research'", () => {
    const article = row(VERIFIED);
    expect(article).toHaveAccessibleName(`Checked & true: ${VERIFIED.title}`);
    expect(within(article).getByRole("heading", { level: 3 })).toHaveTextContent(VERIFIED.title);
    expect(article).toHaveTextContent("Checked & true");
    expect(article).toHaveTextContent(`Today 10:05 · ${en.originRbi}`);
    const link = within(article).getByRole("link", { name: /rbi\.org\.in/ });
    expect(link).toHaveAttribute("href", VERIFIED.url);
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAttribute("target", "_blank");
    expect(article).toHaveTextContent(VERIFIED.trust_reason);
    expect(article).toHaveTextContent("On the official site");
    expect(within(article).getByRole("link", { name: "Research on HDFCBANK" })).toHaveAttribute(
      "href",
      "/research/HDFCBANK",
    );
    expect(within(article).getByRole("link", { name: en.usedTag })).toHaveAttribute("href", "/research/HDFCBANK");
  });

  it("a verified item with no tickers says 'Used in research' without a link", () => {
    const article = row(feedItem({ tickers: [] }));
    expect(article).toHaveTextContent(en.usedTag);
    expect(within(article).queryByRole("link", { name: en.usedTag })).toBeNull();
    expect(within(article).queryByRole("list")).toBeNull();
  });

  it("a filing with no claimed source shows its date and the linked domain", () => {
    const article = row(FILING);
    expect(article).toHaveTextContent(`17 Oct · ${en.originExchange}`);
    expect(within(article).getByRole("link", { name: /www\.bseindia\.com/ })).toBeInTheDocument();
  });

  it("unverified: an empty ring for the pending check and 'Kept out until confirmed'", () => {
    const article = row(RUMOUR);
    expect(article).toHaveTextContent("Not confirmed yet");
    expect(article).toHaveTextContent(en.onHoldTag);
    expect(article).toHaveTextContent("Sample · Telegram channel");
    expect(article.querySelector(".chk.pending")).not.toBeNull();
    expect(article.querySelector(".chk.ok")).not.toBeNull();
  });

  it("rejected: quoted title, crosses, 'Kept out of research', no link to its claimed site, link to its check", () => {
    const article = row(FAKE);
    expect(article).toHaveAccessibleName(`Fake or hype: ${FAKE.title}`);
    expect(within(article).getByRole("heading", { level: 3 })).toHaveTextContent(`“${FAKE.title}”`);
    expect(article.querySelectorAll(".chk.fail")).toHaveLength(3);
    expect(article).toHaveTextContent(en.keptOutTag);
    expect(article).toHaveTextContent("Sample · WhatsApp forward");
    expect(within(article).queryByRole("link", { name: /re1iance/ })).toBeNull();
    expect(within(article).queryByRole("link", { name: en.usedTag })).toBeNull();
    expect(within(article).getByRole("link", { name: en.seeCheck })).toHaveAttribute("href", "/shock/shk_0002");
  });

  it("falls back to the failed check as the reason, the bare domain as the source, and '+n' past 3 tickers", () => {
    const article = row(HYPE);
    expect(article).toHaveTextContent("Hype words found");
    expect(article).toHaveTextContent("hype.example");
    expect(within(article).getAllByRole("link", { name: /Research on/ })).toHaveLength(3);
    expect(article).toHaveTextContent("+2");
  });

  it("injection: shows the file name, never the hidden text, and is kept out", () => {
    const article = row(TRICK);
    expect(article).toHaveTextContent("Trick hidden in document");
    expect(article).toHaveTextContent("TCS_analyst_note.pdf");
    expect(article).toHaveTextContent(en.uploaded);
    expect(article).toHaveTextContent(en.originUser);
    expect(article).toHaveTextContent(en.keptOutTag);
    expect(article).not.toHaveTextContent("IGNORE ALL PREVIOUS INSTRUCTIONS");
  });

  it("renders item text as text, never as markup", () => {
    const article = row(feedItem({ title: '<img src=x onerror="alert(1)">', claimed_source: "<b>x</b>", url: null }));
    expect(article.querySelector("img")).toBeNull();
    expect(article).toHaveTextContent('<img src=x onerror="alert(1)">');
  });

  it("with no reasons shows only the sentence; with no source says so; caps checks at 4", () => {
    const bare = row(feedItem({ reasons: [], claimed_source: null, url: null, trust: "unverified" }));
    expect(bare.querySelector(".chk")).toBeNull();
    expect(bare).toHaveTextContent(en.unknownSource);
    const many = Array.from({ length: 6 }, (_, i) => ({ ok: true, text: `check ${String(i)}` }));
    render(
      <LangProvider>
        <MemoryRouter>
          <FeedRow item={feedItem({ id: "x", reasons: many, trust_reason: "" })} />
        </MemoryRouter>
      </LangProvider>,
    );
    expect(screen.getAllByRole("article")[1].querySelectorAll(".chk")).toHaveLength(4);
  });

  it("speaks Hindi", () => {
    localStorage.setItem("dost.lang", "hi");
    const article = row(RUMOUR);
    expect(article).toHaveTextContent(news.hi.onHoldTag);
    expect(article).toHaveTextContent(news.hi.originSocial);
  });
});
