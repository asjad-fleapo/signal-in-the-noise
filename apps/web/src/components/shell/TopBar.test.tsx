import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { createListenStore, ListenContext, type ListenStore } from "@/features/explain/listenContext";
import { LangProvider } from "@/i18n";
import en from "@/i18n/en";
import { saveConsent } from "@/lib/consent";
import { mockFetch } from "@/test/fixtures";
import AppShell from "./AppShell";

function renderShell(path: string, store: ListenStore = createListenStore()) {
  mockFetch({});
  saveConsent("en"); // past the first-run card (spec 01)
  render(
    <LangProvider>
      <ListenContext.Provider value={store}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="*" element={<p>page</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ListenContext.Provider>
    </LangProvider>,
  );
  return within(screen.getByRole("banner"));
}

describe("TopBar Listen", { timeout: 20_000 }, () => {
  it("opens the Explain card of the stock in view and starts it, on a page without a player", () => {
    const bar = renderShell("/research/TCS");
    expect(bar.getByRole("link", { name: en["top.listen"] })).toHaveAttribute("href", "/explain/TCS?listen=1");
  });

  it("drives the page's player while one is published", async () => {
    const store = createListenStore();
    const bar = renderShell("/", store);
    const toggle = vi.fn();
    act(() => {
      store.set({ status: "loading", toggle });
    });
    expect(bar.getByRole("button", { name: en["top.listen"] })).toBeDisabled();
    act(() => {
      store.set({ status: "playing", toggle });
    });
    const button = bar.getByRole("button", { name: en["top.listen"] });
    expect(button).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(button);
    expect(toggle).toHaveBeenCalledOnce();
    act(() => {
      store.set({ status: "unavailable", toggle });
    });
    expect(bar.queryByRole("button", { name: en["top.listen"] })).toBeNull();
  });
});
