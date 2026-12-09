import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import strings from "@/i18n/strings/report";
import { HDFC, INFY, TCS, renderWith, row, version } from "./__fixtures__/report";
import LedgerTable from "./LedgerTable";

const S = strings.en;

function renderTable(props: Partial<Parameters<typeof LedgerTable>[0]> = {}, lang: "en" | "hi" = "en") {
  const onPage = vi.fn();
  const onSelect = vi.fn();
  renderWith(
    <LedgerTable
      rows={[HDFC, TCS, INFY]}
      total={40}
      page={1}
      loading={false}
      onPage={onPage}
      onSelect={onSelect}
      notScored="Live score starts 6 Jan 2027. Nothing here is scored until then."
      {...props}
    />,
    lang,
  );
  return { onPage, onSelect };
}

const rowOf = (name: string) =>
  screen.getByRole("link", { name: `Open ${name} research` }).closest("tr") as HTMLElement;

describe("LedgerTable", () => {
  it("is a real table with column headers", () => {
    renderTable();
    const heads = screen.getAllByRole("columnheader");
    expect(heads.map((h) => h.textContent)).toEqual([
      "ID",
      "Committed",
      "Stock",
      "Question",
      "Chance /100",
      "Range",
      "Receipts",
      "Status",
      "Version",
    ]);
    expect(heads.every((h) => h.getAttribute("scope") === "col")).toBe(true);
    expect(screen.getByRole("table", { name: S.tableCaption })).toBeInTheDocument();
  });

  it("shows a revised row struck → current with the delta, old band, new receipts, reason and time", () => {
    renderTable();
    const tr = rowOf("HDFC Bank");
    expect(tr).toHaveClass("rev");
    const chance = within(tr).getByLabelText("54 out of 100, was 62, down 8");
    expect(within(chance).getByLabelText("was 62")).toHaveClass("old");
    expect(chance).toHaveTextContent("62 → 54▼8");
    const range = within(tr).getByLabelText("47 to 60, was 55 to 68");
    expect(range.querySelector(".old")).toHaveTextContent("55–68");
    expect(tr).toHaveTextContent("+1 new");
    expect(tr).toHaveTextContent("RBI shock 15:42");
    expect(tr).toHaveTextContent("15:42");
    expect(tr).toHaveTextContent("v1 at 15:30");
    expect(within(tr).getByLabelText("version v2, was v1")).toHaveTextContent("v1 → v2");
  });

  it("marks a rise with ▲ and the word up", () => {
    renderTable();
    const chance = within(rowOf("Tata Consultancy Services")).getByLabelText("49 out of 100, was 47, up 2");
    expect(chance).toHaveTextContent("▲2");
  });

  it("shows one value, the date and a grey v1 for an unrevised row", () => {
    renderTable();
    const tr = rowOf("Infosys");
    expect(tr).not.toHaveClass("rev");
    expect(within(tr).getByLabelText("55 out of 100")).toBeInTheDocument();
    expect(tr.querySelector(".old")).toBeNull();
    expect(within(tr).getByText("v1")).toHaveClass("bg-wait-soft");
    expect(tr).toHaveTextContent("9 Dec");
    expect(tr).not.toHaveTextContent("new");
  });

  it("says no change when a revision kept the same chance, and lists every earlier version", () => {
    const same = row({
      id: "F-0290",
      name: "ITC",
      versions: [
        version({ p_yes: 44, superseded: true }),
        version({ version: 2, p_yes: 41, superseded: true }),
        version({ version: 3, p_yes: 41, reason: null }),
      ],
    });
    renderTable({ rows: [same] });
    const tr = rowOf("ITC");
    expect(within(tr).getByLabelText("41 out of 100, was 41, no change")).not.toHaveTextContent("▼");
    expect(within(tr).getByLabelText("version v3, was v1, v2")).toBeInTheDocument();
  });

  it("states status as words", () => {
    renderTable({
      rows: [
        INFY,
        row({ id: "F-1", name: "Yes Co", status: "resolved_yes" }),
        row({ id: "F-2", name: "No Co", status: "resolved_no" }),
      ],
    });
    expect(within(rowOf("Infosys")).getByText("OPEN")).toBeInTheDocument();
    expect(within(rowOf("Yes Co")).getByText("YES")).toBeInTheDocument();
    expect(within(rowOf("No Co")).getByText("NO")).toBeInTheDocument();
  });

  it("opens the stock's research verdict from a row", () => {
    renderTable();
    expect(screen.getByRole("link", { name: "Open HDFC Bank research" })).toHaveAttribute(
      "href",
      "/research/HDFCBANK?tab=verdict",
    );
  });

  it("reports the hovered or focused row so the chart can follow it", async () => {
    const { onSelect } = renderTable();
    fireEvent.mouseEnter(rowOf("Infosys"));
    expect(onSelect).toHaveBeenLastCalledWith(expect.objectContaining({ ticker: "INFY", firstChance: 55 }));
    await userEvent.tab();
    expect(onSelect).toHaveBeenLastCalledWith(expect.objectContaining({ ticker: "HDFCBANK", firstChance: 62 }));
  });

  it("pages eight at a time", async () => {
    const { onPage } = renderTable();
    expect(screen.getByText("Showing 3 of 40")).toBeInTheDocument();
    expect(screen.getByText("1 of 5")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous 8" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next 8" }));
    expect(onPage).toHaveBeenCalledWith(2);
  });

  it("goes back from a middle page and stops on the last", async () => {
    const { onPage } = renderTable({ page: 5 });
    expect(screen.getByRole("button", { name: "Next 8" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Previous 8" }));
    expect(onPage).toHaveBeenCalledWith(4);
  });

  it("shows eight skeleton rows while loading", () => {
    renderTable({ rows: [], loading: true });
    const body = screen.getAllByRole("rowgroup")[1];
    expect(body).toHaveAttribute("aria-busy", "true");
    expect(body.querySelectorAll("tr")).toHaveLength(8);
    expect(screen.getByRole("button", { name: "Next 8" })).toBeDisabled();
  });

  it("swaps the table for a state card but keeps the guardrail line", () => {
    renderTable({ replace: <p>Nothing yet</p>, notScored: null });
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getByText("Nothing yet")).toBeInTheDocument();
    expect(screen.getByText(/we don.t tip/i)).toBeInTheDocument();
    expect(screen.queryByText(/Live score/)).not.toBeInTheDocument();
  });

  it("says when scoring starts, and never shows a live score", () => {
    renderTable();
    expect(screen.getByText(/Live score starts 6 Jan 2027/)).toBeInTheDocument();
  });

  it("speaks Hindi labels", () => {
    renderTable({}, "hi");
    expect(screen.getByRole("columnheader", { name: "संभावना /100" })).toBeInTheDocument();
    expect(screen.getByLabelText("100 में से 54, पहले 62, 8 घटा")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "HDFC Bank की रिसर्च खोलें" })).toBeInTheDocument();
  });
});
