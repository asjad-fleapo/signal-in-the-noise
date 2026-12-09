import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CONSENT_KEY, clearConsent } from "@/lib/consent";
import { useConsent } from "./useConsent";

afterEach(clearConsent);

describe("useConsent", () => {
  it("re-renders when consent is accepted and reset", () => {
    const { result } = renderHook(() => useConsent());
    expect(result.current.consented).toBe(false);

    let saved = false;
    act(() => {
      saved = result.current.accept("hi");
    });
    expect(saved).toBe(true);
    expect(result.current.consented).toBe(true);
    expect(localStorage.getItem(CONSENT_KEY)).toContain('"lang":"hi"');

    act(() => {
      result.current.reset();
    });
    expect(result.current.consented).toBe(false);
  });
});
