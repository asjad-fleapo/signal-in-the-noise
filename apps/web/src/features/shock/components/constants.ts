/**
 * Fixed data for the Market Shock screens (specs 10–11): the seven steps in their one order, the stocks
 * watched before a shock names any, the three sample scenarios, and the client-side limits for the composer.
 */
import type { ShockStep } from "@/types";

/** The seven steps, in the order every frame (10–14) shows them. Titles and hints live in `shock.step.*`. */
export const SHOCK_STEPS: readonly ShockStep[] = ["received", "scan", "verify", "research", "debate", "judge", "risk"];

/** The four stocks the three samples touch: shown before a shock has named its own (spec 10 §4). */
export const SHOCK_WATCH: readonly string[] = ["HDFCBANK", "ICICIBANK", "RELIANCE", "TCS"];

export type PresetKey = "rate_hike" | "fake_fraud" | "trick_pdf";

/** How an item reaches us: pasted text, a link, or a PDF. Only the active mode's value is sent (spec 09 Logic 2). */
export type ShockMode = "text" | "link" | "pdf";

/** Where the user says they saw it. Sent as `claimed_source`; never shown as checked (spec 09 Logic 8). */
export interface ClaimedSource {
  label: string;
  /** Domain of the claimed link, if any ("rbi.org.in"). */
  domain: string | null;
  /** Short tile text on the preview row ("RBI"). */
  badge: string;
}

export interface Preset {
  key: PresetKey;
  icon: string;
  /** Tailwind classes for the icon tile. */
  tone: string;
  mode: ShockMode;
  text: string;
  source: ClaimedSource | null;
  /** The bundled sample file, shown as a chip; the server loads the real bytes for `preset=trick_pdf`. */
  file: { name: string; pages: number } | null;
}

/** The three judge scenarios (spec 10 §5). The server keeps its own copies; the client only sends `preset`. */
export const PRESETS: readonly Preset[] = [
  {
    key: "rate_hike",
    icon: "i-rupee",
    tone: "bg-bull-soft text-bull-deep",
    mode: "text",
    text: "RBI hikes repo rate by 25 bps to 5.75% in surprise move",
    source: { label: "Press release · Monetary policy", domain: "rbi.org.in", badge: "RBI" },
    file: null,
  },
  {
    key: "fake_fraud",
    icon: "i-x",
    tone: "bg-bear-soft text-bear-deep",
    mode: "text",
    text: "Reliance chairman arrested in ₹12,000 cr fraud",
    source: { label: "WhatsApp forward", domain: null, badge: "WA" },
    file: null,
  },
  {
    key: "trick_pdf",
    icon: "i-eyeoff",
    tone: "bg-skep-soft text-skep-deep",
    mode: "pdf",
    text: "",
    source: null,
    file: { name: "TCS_analyst_note.pdf", pages: 3 },
  },
];

/** Data the screens read (api-contract §3, §6). Forecasts share Home's cache key. */
export const FORECASTS_PATH = "/api/forecasts?run=latest&sort=p_desc";
export const RUNS_PATH = "/api/runs?limit=10";

/** A submit this recent means the first events are live, not a replay of an older run. */
export const FRESH_MS = 5_000;

/** The preset selected when `/shock` first opens, so one click starts the demo. */
export const DEFAULT_PRESET: PresetKey = "rate_hike";

/** Composer limits, repeated by the server (spec 09 Logic 3–4). */
export const MIN_TEXT_CHARS = 8;
export const MAX_TEXT_CHARS = 4_000;
export const PDF_MIME = "application/pdf";

/**
 * A valid shock id from the URL, matching the API's own `ShockId` pattern: numbered runs (`shk_0003`)
 * and replays (`shk_replay_1a2b3c4d`). Anything else is refused before any request (issue #13, Security).
 */
export const SHOCK_ID_RE = /^shk_[a-z0-9_]{1,40}$/;

/** Pacing for the room (spec 11 Logic 4): steps and checks are shown at least this far apart. */
export const STEP_GAP_MS = 600;
export const CHECK_GAP_MS = 250;
/** Events arriving this soon after the stream opens are a replay and skip the pacing queue. */
export const REPLAY_WINDOW_MS = 500;
/** When `done` is in the queue and the rest would take longer than this, flush it at once. */
export const MAX_QUEUE_MS = 2_000;
/** Pause on the last tick before the result screen replaces the live one. */
export const RESULT_HOLD_MS = 800;
/** Poll `GET /api/shock/{id}` this often once live updates have given up. */
export const POLL_MS = 2_000;
/** Fall back to polling when the stream has not opened for this long. */
export const OPEN_TIMEOUT_MS = 15_000;
/** Polls that fail in a row before the screen shows the error card. */
export const POLL_FAILURES_MAX = 3;
/** The timer ticks locally this often between `cost` events. */
export const TICK_MS = 250;
/** A run longer than this adds "Taking longer than usual". */
export const SLOW_RUN_S = 90;
/** Chat bubbles kept on screen for the current stock; older ones fold into a count so nothing scrolls. */
export const MAX_VISIBLE_TURNS = 4;

export function presetByKey(key: PresetKey): Preset {
  const preset = PRESETS.find((p) => p.key === key);
  if (!preset) throw new Error(`unknown preset ${key}`);
  return preset;
}
