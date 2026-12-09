import { describe, expect, it } from "vitest";
import { SHOCK_ID_RE } from "./constants";

describe("SHOCK_ID_RE", () => {
  it.each(["shk_0003", "shk_1", "shk_replay_1a2b3c4d"])("accepts %s", (id) => {
    expect(SHOCK_ID_RE.test(id)).toBe(true);
  });

  it.each([
    "",
    "shk_",
    "shk_ABC",
    "shk_../etc",
    "shk_0003/stream",
    "shk_0003?x=1",
    "xshk_0003",
    `shk_${"a".repeat(41)}`,
  ])("refuses %j", (id) => {
    expect(SHOCK_ID_RE.test(id)).toBe(false);
  });
});
