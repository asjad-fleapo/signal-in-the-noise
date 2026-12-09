/**
 * `useSpeech(text, lang)`: reads text aloud with the browser's Web Speech API (spec 18 Logic, logic/explain-i18n-voice §7).
 * - One utterance per sentence, so the card can highlight the sentence being read and Chrome never cuts a long one off.
 * - Voice order: hi-IN → any hi; en-IN → en-GB → en-US → any en. A local voice wins over a network one.
 * - Hindi text is never sent to an English voice: with no Hindi voice the status is `no-voice`.
 * - Nothing plays until `play()`. Changing the text or language, hiding the tab or unmounting cancels at once.
 * - Speech only: no remote text-to-speech and no audio files are fetched.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import strings from "@/i18n/strings/explain";
import { splitSentences } from "./text";

export type SpeechLang = "en-IN" | "hi-IN";
export type SpeechStatus = "idle" | "loading" | "playing" | "paused" | "unavailable" | "no-voice";

/** The hook's shape, as suggested in spec 18 §10. */
export interface Speech {
  status: SpeechStatus;
  sentenceIndex: number | null;
  sentenceCount: number;
  progress: number;
  elapsedSec: number;
  totalSec: number;
  voiceLabel: string;
  rate: number;
  play: () => void;
  pause: () => void;
  resume: () => void;
  stop: () => void;
  setRate: (r: number) => void;
}

export interface SpeechOptions {
  /** Called when the voice fails mid-way (not when it was cancelled on purpose). */
  onError?: () => void;
}

/** Speed steps for the speed button; the label prints the current one. */
export const RATES = [0.8, 0.9, 1.0] as const;
export const DEFAULT_RATE = 0.9;
/** How long to wait for `voiceschanged` before deciding there is no voice. */
export const VOICE_WAIT_MS = 2_000;
/** If `speechSynthesis.paused` is still false this long after `pause()`, cancel and re-queue on resume. */
export const PAUSE_CHECK_MS = 250;
const TICK_MS = 100;
const MS_PER_S = 1_000;
const RATE_KEY = "dost.rate";
/** Characters spoken per second at rate 1, for the time estimate (the API reports no duration). */
const CHARS_PER_SEC: Record<SpeechLang, number> = { "en-IN": 16, "hi-IN": 11.5 };
const VOICE_ORDER: Record<SpeechLang, string[]> = {
  "hi-IN": ["hi-in", "hi"],
  "en-IN": ["en-in", "en-gb", "en-us", "en"],
};
/** Errors raised by our own `cancel()`: not failures. */
const IGNORED_ERRORS = new Set(["interrupted", "canceled"]);

/** The next speed step after `r` (wraps around). */
export function nextRate(r: number): number {
  return RATES[(RATES.findIndex((x) => x === r) + 1) % RATES.length];
}

const tagOf = (v: SpeechSynthesisVoice) => v.lang.replace(/_/g, "-");

/** Best voice for `lang`, or null. Exact tag first, then prefix; a local voice before a network one. */
export function pickVoice(voices: readonly SpeechSynthesisVoice[], lang: SpeechLang): SpeechSynthesisVoice | null {
  for (const tag of VOICE_ORDER[lang]) {
    const exact = voices.filter((v) => tagOf(v).toLowerCase() === tag);
    const found = exact.length > 0 ? exact : voices.filter((v) => tagOf(v).toLowerCase().startsWith(tag));
    if (found.length > 0) return found.find((v) => v.localService) ?? found[0];
  }
  return null;
}

/** "English (India) voice" / "हिंदी आवाज़ (hi-IN)": named in the voice's own language, with the real tag. */
export function voiceLabel(voice: SpeechSynthesisVoice | null): string {
  if (!voice) return "";
  const tag = tagOf(voice);
  const lower = tag.toLowerCase();
  if (lower.startsWith("hi")) return strings.hi.voiceHi.replace("{tag}", tag);
  if (lower === "en-in") return strings.en.voiceEnIN;
  if (lower === "en-gb") return strings.en.voiceEnGB;
  if (lower === "en-us") return strings.en.voiceEnUS;
  return strings.en.voiceEn.replace("{tag}", tag);
}

function readRate(): number {
  try {
    const saved = Number(localStorage.getItem(RATE_KEY));
    return RATES.some((r) => r === saved) ? saved : DEFAULT_RATE;
  } catch {
    return DEFAULT_RATE;
  }
}

function saveRate(r: number): void {
  try {
    localStorage.setItem(RATE_KEY, String(r));
  } catch {
    /* storage blocked: the speed just won't persist */
  }
}

function getSynth(): SpeechSynthesis | null {
  return typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
}

/** Playback for one `(lang, text)` key; any other key reads as idle. */
interface Playback {
  key: string;
  phase: "idle" | "playing" | "paused";
  index: number | null;
  elapsedMs: number;
  /** Time spent on the current sentence, for the progress estimate. */
  sentenceMs: number;
}

const idle = (key: string): Playback => ({ key, phase: "idle", index: null, elapsedMs: 0, sentenceMs: 0 });

export function useSpeech(text: string, lang: SpeechLang, options: SpeechOptions = {}): Speech {
  const [synth] = useState(getSynth);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => synth?.getVoices() ?? []);
  const [waited, setWaited] = useState(false);
  const [rate, setRateState] = useState(readRate);
  const key = `${lang}|${text}`;
  const [pb, setPb] = useState<Playback>(() => idle(key));

  /** Bumped by every cancel: callbacks from an older queue see a stale number and do nothing. */
  const gen = useRef(0);
  /** True when pause() had to cancel the queue, so resume() must re-queue from the current sentence. */
  const requeue = useRef(false);
  const onError = useRef(options.onError);
  useEffect(() => {
    onError.current = options.onError;
  });

  const sentences = useMemo(() => splitSentences(text), [text]);
  const voice = useMemo(() => pickVoice(voices, lang), [voices, lang]);
  const current = pb.key === key ? pb : idle(key);

  // Voices arrive late (Chrome): read them again on `voiceschanged`, and stop waiting after 2 s.
  useEffect(() => {
    if (!synth) return;
    const load = () => {
      setVoices(synth.getVoices());
    };
    synth.addEventListener("voiceschanged", load);
    // The list may have filled before we subscribed: read it again right away, and once more when the wait ends.
    const first = setTimeout(load, 0);
    const timer = setTimeout(() => {
      load();
      setWaited(true);
    }, VOICE_WAIT_MS);
    return () => {
      synth.removeEventListener("voiceschanged", load);
      clearTimeout(first);
      clearTimeout(timer);
    };
  }, [synth]);

  // Cancel on a new text or language and on unmount (route change). The old key then reads as idle.
  useEffect(
    () => () => {
      gen.current += 1;
      synth?.cancel();
    },
    [key, synth],
  );

  const stop = useCallback(() => {
    gen.current += 1;
    requeue.current = false;
    synth?.cancel();
    setPb(idle(key));
  }, [synth, key]);

  // Hiding the tab stops the voice (spec 18 Logic 19).
  useEffect(() => {
    const onHide = () => {
      if (document.visibilityState === "hidden") stop();
    };
    document.addEventListener("visibilitychange", onHide);
    return () => {
      document.removeEventListener("visibilitychange", onHide);
    };
  }, [stop]);

  // Clock and progress: tick while playing; pausing stops the tick, so the clock pauses with the voice.
  const playing = current.phase === "playing";
  useEffect(() => {
    if (!playing) return;
    let last = Date.now();
    const id = setInterval(() => {
      const now = Date.now();
      const dt = now - last;
      last = now;
      setPb((p) => (p.key === key ? { ...p, elapsedMs: p.elapsedMs + dt, sentenceMs: p.sentenceMs + dt } : p));
    }, TICK_MS);
    return () => {
      clearInterval(id);
    };
  }, [playing, key]);

  /** Cancel whatever is queued and queue one utterance per sentence from `start`. */
  const speakFrom = useCallback(
    (start: number, r: number, elapsedMs: number) => {
      if (!synth || !voice) return;
      gen.current += 1;
      const mine = gen.current;
      requeue.current = false;
      synth.cancel();
      const last = sentences.length - 1;
      sentences.slice(start).forEach((sentence, k) => {
        const i = start + k;
        const u = new SpeechSynthesisUtterance(sentence);
        u.lang = lang;
        u.voice = voice;
        u.rate = r;
        u.pitch = 1;
        u.onstart = () => {
          if (gen.current !== mine) return;
          setPb((p) => (p.key === key ? { ...p, index: i, sentenceMs: 0 } : p));
        };
        u.onend = () => {
          if (gen.current !== mine || i !== last) return;
          gen.current += 1;
          setPb(idle(key));
        };
        u.onerror = (e) => {
          if (gen.current !== mine || IGNORED_ERRORS.has(e.error)) return;
          gen.current += 1;
          synth.cancel();
          setPb(idle(key));
          onError.current?.();
        };
        synth.speak(u);
      });
      setPb({ key, phase: "playing", index: start, elapsedMs, sentenceMs: 0 });
    },
    [synth, voice, sentences, lang, key],
  );

  const play = useCallback(() => {
    if (sentences.length > 0) speakFrom(0, rate, 0);
  }, [speakFrom, sentences.length, rate]);

  const pause = useCallback(() => {
    if (!synth || current.phase !== "playing") return;
    synth.pause();
    setPb((p) => ({ ...p, phase: "paused" }));
    const mine = gen.current;
    // Some engines (Android Chrome) ignore pause(): cancel, and resume() re-queues from the same sentence.
    setTimeout(() => {
      if (gen.current !== mine || synth.paused) return;
      gen.current += 1;
      requeue.current = true;
      synth.cancel();
    }, PAUSE_CHECK_MS);
  }, [synth, current.phase]);

  const resume = useCallback(() => {
    if (!synth || current.phase !== "paused") return;
    if (requeue.current) {
      speakFrom(current.index ?? 0, rate, current.elapsedMs);
      return;
    }
    synth.resume();
    setPb((p) => ({ ...p, phase: "playing" }));
  }, [synth, current.phase, current.index, current.elapsedMs, speakFrom, rate]);

  const setRate = useCallback(
    (r: number) => {
      setRateState(r);
      saveRate(r);
      if (current.phase === "playing") speakFrom(current.index ?? 0, r, current.elapsedMs);
      else if (current.phase === "paused" && synth) {
        // Re-queue at the new speed when the listener resumes.
        gen.current += 1;
        requeue.current = true;
        synth.cancel();
      }
    },
    [current.phase, current.index, current.elapsedMs, speakFrom, synth],
  );

  let status: SpeechStatus;
  if (!synth) status = "unavailable";
  else if (voice) status = current.phase;
  else if (!waited) status = "loading";
  else status = lang === "hi-IN" && pickVoice(voices, "en-IN") ? "no-voice" : "unavailable";

  const cps = CHARS_PER_SEC[lang] * rate;
  const totalChars = sentences.reduce((n, s) => n + s.length, 0);
  let progress = 0;
  if (current.index !== null && totalChars > 0) {
    const done = sentences.slice(0, current.index).reduce((n, s) => n + s.length, 0);
    const len = current.index < sentences.length ? sentences[current.index].length : 0;
    const frac = len === 0 ? 0 : Math.min(1, current.sentenceMs / ((len / cps) * MS_PER_S));
    progress = Math.min(1, (done + len * frac) / totalChars);
  }

  return {
    status,
    sentenceIndex: current.index,
    sentenceCount: sentences.length,
    progress,
    elapsedSec: Math.floor(current.elapsedMs / MS_PER_S),
    totalSec: Math.round(text.length / cps),
    voiceLabel: voiceLabel(voice),
    rate,
    play,
    pause,
    resume,
    stop,
    setRate,
  };
}

/** One button for Listen / Pause / Resume, shared by the card and the top bar. */
export function toggleSpeech(s: Pick<Speech, "status" | "play" | "pause" | "resume">): void {
  if (s.status === "playing") s.pause();
  else if (s.status === "paused") s.resume();
  else if (s.status === "idle") s.play();
}
