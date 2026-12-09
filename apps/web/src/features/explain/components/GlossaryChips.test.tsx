import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/explain";
import { EXPLAIN_EN } from "./__fixtures__/explain";
import GlossaryChips, { MAX_TERMS } from "./GlossaryChips";

const renderChips = (items: { term: string; meaning: string }[]) =>
  render(
    <LangProvider>
      <GlossaryChips items={items} />
    </LangProvider>,
  );

describe("GlossaryChips", () => {
  it("lists each term with its meaning as a definition list", () => {
    renderChips(EXPLAIN_EN.glossary);
    const section = screen.getByRole("region", { name: strings.en.glossaryTitle });
    const terms = within(section).getAllByRole("term");
    expect(terms.map((t) => t.textContent)).toEqual(["Net interest margin", "NPA", "Beat the Nifty"]);
    expect(within(section).getAllByRole("definition")[1]).toHaveTextContent("Loans not being repaid.");
  });

  it("shows at most four terms", () => {
    const many = Array.from({ length: 6 }, (_, i) => ({ term: `T${String(i)}`, meaning: `M${String(i)}` }));
    renderChips(many);
    expect(screen.getAllByRole("term")).toHaveLength(MAX_TERMS);
  });

  it("renders nothing without terms", () => {
    const { container } = renderChips([]);
    expect(container).toBeEmptyDOMElement();
  });
});
