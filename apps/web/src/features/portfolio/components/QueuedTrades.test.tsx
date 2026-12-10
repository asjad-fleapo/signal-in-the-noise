import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/portfolio";
import type { PendingTrade } from "@/types";
import { QUEUED } from "./__fixtures__/portfolio";
import QueuedTrades from "./QueuedTrades";

const S = strings.en;
const H = strings.hi;

function renderLine(queued: readonly PendingTrade[], lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  return render(
    <LangProvider>
      <QueuedTrades queued={queued} />
    </LangProvider>,
  );
}

describe("QueuedTrades", () => {
  it("renders nothing when no paper trade is waiting", () => {
    const { container } = renderLine([]);
    expect(container).toBeEmptyDOMElement();
  });

  it("says one change is waiting and the close it fills at", () => {
    renderLine(QUEUED.slice(0, 1));
    expect(screen.getByText("1 practice change waiting · it fills at the close on 11 Dec")).toBeInTheDocument();
    expect(screen.getByText(/ITC 0\.0% → 3\.8%/)).toBeInTheDocument();
    expect(screen.queryByText(/more/)).toBeNull();
  });

  it("counts many changes, names the newest two with the next fill date, and says why they are not held yet", () => {
    renderLine(QUEUED);
    expect(
      screen.getByText("3 practice changes waiting · the next ones fill at the close on 10 Dec"),
    ).toBeInTheDocument();
    const preview = screen.getByText(/ITC 0\.0% → 3\.8% · HDFC Bank 6\.0% → 3\.0% · \+1 more/);
    expect(preview).toHaveTextContent(S.queuedWhy);
  });

  it("opens the full list from the keyboard, with add and trim in words, and closes it again", async () => {
    renderLine(QUEUED);
    const toggle = screen.getByRole("button", { name: S.queuedShow });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    toggle.focus();
    await userEvent.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAccessibleName(S.queuedHide);
    const region = screen.getByRole("region", { name: S.queuedListAria });
    expect(toggle).toHaveAttribute("aria-controls", region.id);
    expect(region).toHaveAttribute("tabindex", "0"); // the scrollable list is reachable by keyboard
    const list = within(region).getByRole("list");
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      `▲${S.queuedAdd}ITC0.0% → 3.8%fills 11 Dec`,
      `▼${S.queuedTrim}HDFC Bank6.0% → 3.0%fills 11 Dec`,
      `▲${S.queuedAdd}Tata Consultancy Services3.0% → 4.5%fills 10 Dec`,
    ]);
    await userEvent.click(toggle);
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("speaks Hindi with Latin digits", async () => {
    renderLine(QUEUED, "hi");
    expect(screen.getByText("3 अभ्यास बदलाव बाक़ी · अगले 10 दिसं के बंद भाव पर भरेंगे")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: H.queuedShow }));
    const list = screen.getByRole("region", { name: H.queuedListAria });
    expect(within(list).getAllByText(H.queuedAdd)).toHaveLength(2);
    expect(within(list).getByText(H.queuedTrim)).toBeInTheDocument();
  });
});
