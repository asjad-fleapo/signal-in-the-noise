import { act, render, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import en from "./en";
import hi from "./hi";
import { LangProvider, useLang } from "./index";

const wrapper = ({ children }: { children: ReactNode }) => <LangProvider>{children}</LangProvider>;

describe("dictionaries", () => {
  it("Hindi has every English key, none empty", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
    for (const value of Object.values(hi)) expect(value.trim()).not.toBe("");
  });
});

describe("LangProvider", () => {
  it("starts in English and marks the document", () => {
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.lang).toBe("en");
    expect(result.current.t("nav.home")).toBe(en["nav.home"]);
    expect(document.documentElement.lang).toBe("en");
    expect(document.body.dataset.lang).toBe("en");
  });

  it("switches EN → HI → EN and persists the choice", () => {
    const { result } = renderHook(() => useLang(), { wrapper });
    act(() => {
      result.current.setLang("hi");
    });
    expect(result.current.lang).toBe("hi");
    expect(result.current.t("nav.home")).toBe(hi["nav.home"]);
    expect(document.documentElement.lang).toBe("hi");
    expect(document.body.dataset.lang).toBe("hi");
    expect(localStorage.getItem("dost.lang")).toBe("hi");

    act(() => {
      result.current.setLang("en");
    });
    expect(result.current.t("nav.home")).toBe(en["nav.home"]);
    expect(localStorage.getItem("dost.lang")).toBe("en");
  });

  it("restores the saved language on load", () => {
    localStorage.setItem("dost.lang", "hi");
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.lang).toBe("hi");
  });

  it("falls back to English and still switches when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.lang).toBe("en");
    act(() => {
      result.current.setLang("hi");
    });
    expect(result.current.lang).toBe("hi");
  });

  it("ignores an unknown saved language", () => {
    localStorage.setItem("dost.lang", "fr");
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.lang).toBe("en");
  });

  it("serves screen namespaces as area.key in both languages", () => {
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.t("state.loadingTitle", { done: 12, total: 40 })).toBe("The team is reading… 12 of 40");
    act(() => {
      result.current.setLang("hi");
    });
    expect(result.current.t("state.loadingTitle", { done: 12, total: 40 })).toBe("टीम पढ़ रही है… 40 में से 12");
  });

  it("fills {placeholders}", () => {
    const { result } = renderHook(() => useLang(), { wrapper });
    expect(result.current.t("side.stocks", { done: 12, total: 40 })).toBe("12 of 40 stocks");
  });

  it("throws a clear error outside the provider", () => {
    function Orphan() {
      useLang();
      return null;
    }
    vi.spyOn(console, "error").mockImplementation(() => undefined); // React logs the thrown error
    expect(() => render(<Orphan />)).toThrow(/LangProvider/);
  });
});
