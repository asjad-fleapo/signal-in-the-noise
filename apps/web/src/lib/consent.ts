/**
 * First-run consent (spec 01, guardrails.md §5): the user has read "we teach, we don't tip", paper money only,
 * not SEBI-registered, and ticked the box. Stored on this device only, never sent to the server, and holding
 * no personal data. When localStorage is blocked (private mode) the record lives in memory for the session.
 */
import type { Lang } from "@/types";

/** Bump the version (and the key) when the guardrail wording changes in a way that matters: old consent stops counting. */
export const CONSENT_KEY = "dost.consent.v1";
export const CONSENT_VERSION = 1;
export const WELCOME_PATH = "/welcome";

export interface ConsentRecord {
  v: typeof CONSENT_VERSION;
  /** ISO time in IST, e.g. "2026-12-09T15:31:04+05:30". */
  accepted_at: string;
  lang: Lang;
}

const IST_OFFSET_MS = 330 * 60_000;
let memory: ConsentRecord | null = null;
const listeners = new Set<() => void>();

/** `at` as an IST timestamp with an explicit +05:30 offset. */
export function istTimestamp(at: Date): string {
  return new Date(at.getTime() + IST_OFFSET_MS).toISOString().slice(0, 19) + "+05:30";
}

/** A stored value counts only if it parses, has the current version and a string `accepted_at`. */
export function parseConsent(raw: string | null): ConsentRecord | null {
  if (raw === null) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== "object" || value === null) return null;
    const rec = value as Partial<ConsentRecord>;
    if (rec.v !== CONSENT_VERSION || typeof rec.accepted_at !== "string") return null;
    return { v: CONSENT_VERSION, accepted_at: rec.accepted_at, lang: rec.lang === "hi" ? "hi" : "en" };
  } catch {
    return null;
  }
}

function readStored(): string | null {
  try {
    return localStorage.getItem(CONSENT_KEY);
  } catch {
    return null;
  }
}

function notify() {
  for (const fn of listeners) fn();
}

/** The current consent record: the stored one, else the in-memory fallback. */
export function readConsent(): ConsentRecord | null {
  return parseConsent(readStored()) ?? memory;
}

export function hasConsent(): boolean {
  return readConsent() !== null;
}

/** Whether a consent record can be written to this device (false in a locked-down private window). */
export function canPersist(): boolean {
  const probe = `${CONSENT_KEY}.probe`;
  try {
    localStorage.setItem(probe, "1");
    localStorage.removeItem(probe);
    return true;
  } catch {
    return false;
  }
}

/** Record consent. Returns false when it could only be kept in memory (it will be asked again next visit). */
export function saveConsent(lang: Lang, at: Date = new Date()): boolean {
  const record: ConsentRecord = { v: CONSENT_VERSION, accepted_at: istTimestamp(at), lang };
  let saved = true;
  try {
    localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
    memory = null;
  } catch {
    memory = record; // blocked storage: keep it for this session only
    saved = false;
  }
  notify();
  return saved;
}

/** Forget consent (the demo reset, `/welcome?reset=1`). Touches nothing else in storage. */
export function clearConsent(): void {
  memory = null;
  try {
    localStorage.removeItem(CONSENT_KEY);
  } catch {
    /* blocked storage: nothing was stored there */
  }
  notify();
}

/** For `useSyncExternalStore`: called whenever consent is saved or cleared. */
export function subscribeConsent(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

/** Where to send a visitor without consent: the card, remembering the page they asked for. */
export function welcomeUrl(pathAndSearch: string): string {
  return `${WELCOME_PATH}?next=${encodeURIComponent(pathAndSearch)}`;
}

/**
 * The page to open after consent. Only same-site paths are allowed ("/x", not "//evil.com" or "https://…"),
 * and never the card itself, so `?next=` cannot be used as an open redirect.
 */
export function safeNext(raw: string | null): string {
  if (!raw?.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) return "/";
  if (raw === WELCOME_PATH || raw.startsWith(`${WELCOME_PATH}?`) || raw.startsWith(`${WELCOME_PATH}/`)) return "/";
  return raw;
}

/** The language key written by `LangProvider` (i18n/index.tsx) as soon as a language button is pressed. */
const LANG_KEY = "dost.lang";

/** Spec 01 Logic 4: with no saved language, a Hindi browser starts the card in Hindi. */
export function browserWantsHindi(): boolean {
  try {
    if (localStorage.getItem(LANG_KEY) !== null) return false;
  } catch {
    /* blocked storage: fall through to the browser language */
  }
  return navigator.language.toLowerCase().startsWith("hi");
}
