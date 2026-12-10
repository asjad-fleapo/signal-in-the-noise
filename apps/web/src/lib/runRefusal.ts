/**
 * Why `POST /api/runs` refused to start a run (issue #70): a run spends paid AI calls, so the API needs the
 * owner's run key and holds a cooldown and a daily ₹ cap. Each page maps the kind to its own EN/HI toast.
 */

/** The header that carries the owner's run key. The key is never stored: it lives only in the dialog. */
export const RUN_TOKEN_HEADER = "X-Run-Token";

export type RunRefusal = "locked" | "badKey" | "cooldown" | "cap";

const BY_CODE: Readonly<Record<string, RunRefusal>> = {
  runs_locked: "locked",
  run_token_required: "locked",
  run_token_invalid: "badKey",
  run_cooldown: "cooldown",
  daily_spend_cap: "cap",
};

/** The refusal behind an API error code, or null when the code is not one of the spend-guard codes. */
export function runRefusal(code: string | undefined): RunRefusal | null {
  return code !== undefined && Object.hasOwn(BY_CODE, code) ? BY_CODE[code] : null;
}
