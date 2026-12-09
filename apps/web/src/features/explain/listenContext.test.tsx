import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  createListenStore,
  ListenContext,
  useListenControl,
  usePublishListen,
  type ListenControl,
} from "./listenContext";

describe("createListenStore", () => {
  it("stores the control and tells subscribers until they unsubscribe", () => {
    const store = createListenStore();
    const fn = vi.fn();
    const off = store.subscribe(fn);
    const control: ListenControl = { status: "idle", toggle: vi.fn() };
    store.set(control);
    expect(store.get()).toBe(control);
    expect(fn).toHaveBeenCalledOnce();
    off();
    store.set(null);
    expect(fn).toHaveBeenCalledOnce();
    expect(store.get()).toBeNull();
  });
});

describe("usePublishListen / useListenControl", () => {
  it("shares the page's control with the top bar while the page is mounted", () => {
    const store = createListenStore();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ListenContext.Provider value={store}>{children}</ListenContext.Provider>
    );
    const reader = renderHook(() => useListenControl(), { wrapper });
    expect(reader.result.current).toBeNull();

    const control: ListenControl = { status: "playing", toggle: vi.fn() };
    const page = renderHook(
      ({ c }) => {
        usePublishListen(c);
      },
      { wrapper, initialProps: { c: control } },
    );
    expect(reader.result.current).toBe(control);

    act(() => {
      page.unmount();
    });
    expect(reader.result.current).toBeNull();
  });
});
