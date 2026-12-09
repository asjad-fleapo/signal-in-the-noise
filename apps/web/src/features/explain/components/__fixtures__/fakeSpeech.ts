/**
 * A fake Web Speech engine for tests: no sound, no network. `installSpeech()` stubs `window.speechSynthesis` and
 * `SpeechSynthesisUtterance`; tests drive the queued utterances' `onstart` / `onend` / `onerror` by hand.
 */
import { vi } from "vitest";

type Handler = ((ev: { error?: string }) => void) | null;

export class FakeUtterance {
  text: string;
  lang = "";
  voice: SpeechSynthesisVoice | null = null;
  rate = 1;
  pitch = 1;
  onstart: Handler = null;
  onend: Handler = null;
  onerror: Handler = null;
  constructor(text: string) {
    this.text = text;
  }
}

export function voice(lang: string, name = lang, localService = true): SpeechSynthesisVoice {
  return { lang, name, localService, default: false, voiceURI: name };
}

export class FakeSynth extends EventTarget {
  voices: SpeechSynthesisVoice[];
  /** Every utterance spoken since the last `cancel()`, in order. */
  queue: FakeUtterance[] = [];
  paused = false;
  /** Set false to mimic engines (Android Chrome) whose pause() does nothing. */
  pauseWorks = true;

  constructor(voices: SpeechSynthesisVoice[]) {
    super();
    this.voices = voices;
  }

  getVoices = () => this.voices;
  speak = vi.fn((u: FakeUtterance) => {
    this.queue.push(u);
  });
  cancel = vi.fn(() => {
    this.queue = [];
    this.paused = false;
  });
  pause = vi.fn(() => {
    if (this.pauseWorks) this.paused = true;
  });
  resume = vi.fn(() => {
    this.paused = false;
  });

  /** Replace the voice list and fire `voiceschanged`, as Chrome does when voices arrive late. */
  setVoices(v: SpeechSynthesisVoice[]): void {
    this.voices = v;
    this.dispatchEvent(new Event("voiceschanged"));
  }

  /** Fire `onstart` of the queued utterance at `k`. */
  start(k: number): void {
    this.queue[k].onstart?.({});
  }

  /** Fire `onend` of the queued utterance at `k`. */
  end(k: number): void {
    this.queue[k].onend?.({});
  }

  /** Fire `onerror` of the queued utterance at `k`. */
  fail(k: number, error: string): void {
    this.queue[k].onerror?.({ error });
  }
}

/** Install a fake engine with these voices. Undo with `vi.unstubAllGlobals()`. */
export function installSpeech(voices: SpeechSynthesisVoice[]): FakeSynth {
  const synth = new FakeSynth(voices);
  vi.stubGlobal("speechSynthesis", synth);
  vi.stubGlobal("SpeechSynthesisUtterance", FakeUtterance);
  return synth;
}

export const EN_IN = voice("en-IN", "Rishi");
export const HI_IN = voice("hi-IN", "Lekha");
