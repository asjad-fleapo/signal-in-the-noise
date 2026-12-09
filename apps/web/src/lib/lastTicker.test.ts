import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_TICKER, lastTicker, setLastTicker } from "./lastTicker";

describe("lastTicker", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("defaults when nothing is saved", () => {
    expect(lastTicker()).toBe(DEFAULT_TICKER);
  });

  it("remembers the last ticker in upper case", () => {
    setLastTicker("tcs");
    expect(lastTicker()).toBe("TCS");
  });

  it("treats an empty value as unset", () => {
    localStorage.setItem("dost.lastTicker", "");
    expect(lastTicker()).toBe(DEFAULT_TICKER);
  });

  it("falls back quietly when storage is blocked", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => {
      setLastTicker("INFY");
    }).not.toThrow();
    expect(lastTicker()).toBe(DEFAULT_TICKER);
  });
});
