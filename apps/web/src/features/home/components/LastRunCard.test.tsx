import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { LangProvider } from "@/i18n";
import en from "@/i18n/strings/home";
import LastRunCard from "./LastRunCard";

const noop = () => undefined;

function renderCard(props: Partial<Parameters<typeof LastRunCard>[0]>) {
  return render(
    <LangProvider>
      <MemoryRouter>
        <LastRunCard
          run={null}
          failed={false}
          loading={false}
          active={null}
          showRunAgain
          canRun
          onRunAgain={noop}
          onRetry={noop}
          {...props}
        />
      </MemoryRouter>
    </LangProvider>,
  );
}

describe("LastRunCard", () => {
  it("says a run is starting before the POST answers, with Run again disabled", () => {
    renderCard({ active: { id: null, done: 0, total: 40, inr: null } });
    expect(screen.getByRole("heading", { name: en.en.runStarting })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.en.runAgain })).toBeDisabled();
    expect(screen.getByRole("region")).toHaveAttribute("aria-busy", "true");
  });

  it("shows a skeleton while the last run loads", () => {
    renderCard({ loading: true });
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryByText(en.en.runNone)).toBeNull();
  });
});
