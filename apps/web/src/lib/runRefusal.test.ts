import { describe, expect, it } from "vitest";
import { runRefusal } from "./runRefusal";

describe("runRefusal", () => {
  it.each([
    ["runs_locked", "locked"],
    ["run_token_required", "locked"],
    ["run_token_invalid", "badKey"],
    ["run_cooldown", "cooldown"],
    ["daily_spend_cap", "cap"],
  ])("maps %s to %s", (code, kind) => {
    expect(runRefusal(code)).toBe(kind);
  });

  it("ignores other codes, inherited keys and a missing code", () => {
    expect(runRefusal("run_in_progress")).toBeNull();
    expect(runRefusal("toString")).toBeNull();
    expect(runRefusal(undefined)).toBeNull();
  });
});
