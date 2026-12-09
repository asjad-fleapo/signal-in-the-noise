/**
 * The composer's content and its client-side checks (spec 09 Logic 2–5). The server repeats every check;
 * these only stop an obviously bad request before it is sent. Nothing here reads or parses a PDF.
 */
import { MAX_UPLOAD_BYTES } from "@/lib/api";
import {
  type ClaimedSource,
  MAX_TEXT_CHARS,
  MIN_TEXT_CHARS,
  PDF_MIME,
  type Preset,
  type PresetKey,
  type ShockMode,
} from "./constants";

export interface ShockDraft {
  mode: ShockMode;
  /** Exactly as typed: never trimmed or rewritten (spec 09 Logic 7). */
  text: string;
  url: string;
  file: File | null;
  /** The bundled sample a preset stands for; it has no bytes in the browser. */
  sampleFile: Preset["file"];
  source: ClaimedSource | null;
}

export type DraftError = "empty" | "short" | "long" | "url" | "type" | "size";

export function emptyDraft(mode: ShockMode = "text"): ShockDraft {
  return { mode, text: "", url: "", file: null, sampleFile: null, source: null };
}

export function draftFromPreset(p: Preset): ShockDraft {
  return { mode: p.mode, text: p.text, url: "", file: null, sampleFile: p.file, source: p.source };
}

/** Wrong type or too big: refused when chosen, before anything is sent. */
export function fileError(f: File): "type" | "size" | null {
  if (f.type !== PDF_MIME && !f.name.toLowerCase().endsWith(".pdf")) return "type";
  if (f.size > MAX_UPLOAD_BYTES) return "size";
  return null;
}

function isWebLink(raw: string): boolean {
  try {
    const u = new URL(raw.trim());
    return u.protocol === "https:" || u.protocol === "http:";
  } catch {
    return false;
  }
}

/** Why the active mode's value cannot be sent yet, or null when it can. */
export function draftError(d: ShockDraft): DraftError | null {
  if (d.mode === "text") {
    const visible = d.text.replace(/\s/g, "").length;
    if (visible === 0) return "empty";
    if (d.text.length > MAX_TEXT_CHARS) return "long";
    return visible < MIN_TEXT_CHARS ? "short" : null;
  }
  if (d.mode === "link") {
    if (d.url.trim() === "") return "empty";
    return isWebLink(d.url) ? null : "url";
  }
  if (d.file) return fileError(d.file);
  return d.sampleFile ? null : "empty";
}

/** Domain of a typed link for the preview row, or null while it is not a link yet. */
export function linkDomain(raw: string): string | null {
  return isWebLink(raw) ? new URL(raw.trim()).hostname : null;
}

/**
 * The POST body. An untouched preset sends only `preset`; otherwise only the active mode's value is sent,
 * with the claimed source as `claimed_source` (spec 10 Logic 4, spec 09 Logic 2).
 */
export function toFormData(d: ShockDraft, preset: PresetKey | null): FormData {
  const form = new FormData();
  if (preset) {
    form.set("preset", preset);
    return form;
  }
  if (d.mode === "text") {
    form.set("text", d.text);
    if (d.source) form.set("claimed_source", d.source.domain ?? d.source.label);
  } else if (d.mode === "link") {
    form.set("url", d.url.trim());
  } else if (d.file) {
    form.set("file", d.file, d.file.name);
  }
  return form;
}
