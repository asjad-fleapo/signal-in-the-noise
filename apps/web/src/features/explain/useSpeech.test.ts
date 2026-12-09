import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EN_IN, HI_IN, installSpeech, voice } from "./components/__fixtures__/fakeSpeech";
import {
  DEFAULT_RATE,
  PAUSE_CHECK_MS,
  VOICE_WAIT_MS,
  nextRate,
  pickVoice,
  toggleSpeech,
  useSpeech,
  voiceLabel,
  type SpeechLang,
} from "./useSpeech";

const EN_TEXT = "One. Two? Three!";
const HI_TEXT = "एक। दो। तीन।";

function setup(text = EN_TEXT, lang: SpeechLang = "en-IN", onError?: () => void) {
  return renderHook(({ t, l }) => useSpeech(t, l, { onError }), { initialProps: { t: text, l: lang } });
}

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("pickVoice", () => {
  it("prefers hi-IN, then any hi, and never an English voice for Hindi", () => {
    expect(pickVoice([EN_IN, HI_IN], "hi-IN")).toBe(HI_IN);
    const hiOnly = voice("hi", "Plain hi");
    expect(pickVoice([EN_IN, hiOnly], "hi-IN")).toBe(hiOnly);
    expect(pickVoice([EN_IN], "hi-IN")).toBeNull();
  });

  it("falls through en-IN → en-GB → en-US → any en, and reads underscore tags", () => {
    const gb = voice("en_GB", "Daniel");
    const us = voice("en-US", "Fred");
    const au = voice("en-AU", "Karen");
    expect(pickVoice([us, gb, EN_IN], "en-IN")).toBe(EN_IN);
    expect(pickVoice([us, gb], "en-IN")).toBe(gb);
    expect(pickVoice([au, us], "en-IN")).toBe(us);
    expect(pickVoice([au], "en-IN")).toBe(au);
    expect(pickVoice([], "en-IN")).toBeNull();
  });

  it("prefers a local voice over a network one", () => {
    const network = voice("hi-IN", "Google हिन्दी", false);
    expect(pickVoice([network, HI_IN], "hi-IN")).toBe(HI_IN);
    expect(pickVoice([network], "hi-IN")).toBe(network);
  });
});

describe("voiceLabel", () => {
  it("names the voice in its own language with the real tag", () => {
    expect(voiceLabel(HI_IN)).toBe("हिंदी आवाज़ (hi-IN)");
    expect(voiceLabel(EN_IN)).toBe("English (India) voice");
    expect(voiceLabel(voice("en-GB"))).toBe("English (UK) voice");
    expect(voiceLabel(voice("en-US"))).toBe("English (US) voice");
    expect(voiceLabel(voice("en-AU"))).toBe("English voice (en-AU)");
    expect(voiceLabel(null)).toBe("");
  });
});

describe("nextRate", () => {
  it("cycles 0.8 → 0.9 → 1.0 → 0.8", () => {
    expect(nextRate(0.8)).toBe(0.9);
    expect(nextRate(0.9)).toBe(1);
    expect(nextRate(1)).toBe(0.8);
    expect(nextRate(1.7)).toBe(0.8);
  });
});

describe("toggleSpeech", () => {
  const fns = () => ({ play: vi.fn(), pause: vi.fn(), resume: vi.fn() });
  it.each([
    ["idle", "play"],
    ["playing", "pause"],
    ["paused", "resume"],
  ] as const)("%s → %s", (status, called) => {
    const f = fns();
    toggleSpeech({ status, ...f });
    expect(f[called]).toHaveBeenCalledOnce();
  });
  it("does nothing while loading or without a voice", () => {
    const f = fns();
    toggleSpeech({ status: "loading", ...f });
    toggleSpeech({ status: "no-voice", ...f });
    toggleSpeech({ status: "unavailable", ...f });
    expect([f.play, f.pause, f.resume].some((fn) => fn.mock.calls.length > 0)).toBe(false);
  });
});

describe("useSpeech", () => {
  it("is unavailable when the browser has no speechSynthesis", () => {
    const { result } = setup();
    expect(result.current.status).toBe("unavailable");
    expect(result.current.voiceLabel).toBe("");
    act(() => {
      result.current.play();
      result.current.pause();
      result.current.resume();
      result.current.stop();
    });
    expect(result.current.status).toBe("unavailable");
  });

  it("is idle on load: nothing is spoken until play()", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    expect(result.current.status).toBe("idle");
    expect(result.current.sentenceCount).toBe(3);
    expect(result.current.voiceLabel).toBe("English (India) voice");
    expect(result.current.rate).toBe(DEFAULT_RATE);
    expect(result.current.totalSec).toBe(Math.round(EN_TEXT.length / (16 * DEFAULT_RATE)));
    act(() => {
      vi.advanceTimersByTime(VOICE_WAIT_MS * 2);
    });
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it("waits for voices that arrive late, then picks one", () => {
    const synth = installSpeech([]);
    const { result } = setup(HI_TEXT, "hi-IN");
    expect(result.current.status).toBe("loading");
    act(() => {
      synth.setVoices([EN_IN, HI_IN]);
    });
    expect(result.current.status).toBe("idle");
    expect(result.current.voiceLabel).toBe("हिंदी आवाज़ (hi-IN)");
  });

  it("reads voices that loaded before it subscribed", () => {
    const synth = installSpeech([]);
    const { result } = setup();
    synth.voices = [EN_IN]; // filled without an event
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(result.current.status).toBe("idle");
  });

  it("says no-voice for Hindi without a Hindi voice, and never queues Hindi on an English voice", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup(HI_TEXT, "hi-IN");
    expect(result.current.status).toBe("loading");
    act(() => {
      vi.advanceTimersByTime(VOICE_WAIT_MS);
    });
    expect(result.current.status).toBe("no-voice");
    act(() => {
      result.current.play();
    });
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it("is unavailable after the wait when there is no voice at all", () => {
    installSpeech([]);
    const { result } = setup(HI_TEXT, "hi-IN");
    act(() => {
      vi.advanceTimersByTime(VOICE_WAIT_MS);
    });
    expect(result.current.status).toBe("unavailable");
  });

  it("queues one utterance per sentence and follows onstart / onend", () => {
    const synth = installSpeech([HI_IN]);
    const { result } = setup(HI_TEXT, "hi-IN");
    act(() => {
      result.current.play();
    });
    expect(synth.cancel).toHaveBeenCalled();
    expect(synth.queue.map((u) => u.text)).toEqual(["एक।", "दो।", "तीन।"]);
    expect(synth.queue.every((u) => u.lang === "hi-IN" && u.voice === HI_IN && u.rate === DEFAULT_RATE)).toBe(true);
    expect(result.current.status).toBe("playing");
    expect(result.current.sentenceIndex).toBe(0);

    act(() => {
      synth.start(1);
    });
    expect(result.current.sentenceIndex).toBe(1);
    act(() => {
      synth.end(1); // not the last: still playing
    });
    expect(result.current.status).toBe("playing");
    act(() => {
      synth.start(2);
      synth.end(2);
    });
    expect(result.current.status).toBe("idle");
    expect(result.current.sentenceIndex).toBeNull();
    expect(result.current.progress).toBe(0);
  });

  it("does nothing on play() with empty text", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup("");
    act(() => {
      result.current.play();
    });
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it("advances the clock and progress while playing, and freezes them while paused", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.play();
      synth.start(0);
    });
    act(() => {
      vi.advanceTimersByTime(1_500);
    });
    expect(result.current.elapsedSec).toBe(1);
    expect(result.current.progress).toBeGreaterThan(0);
    expect(result.current.progress).toBeLessThanOrEqual(1);
    act(() => {
      result.current.pause();
    });
    const frozen = result.current.progress;
    act(() => {
      vi.advanceTimersByTime(2_000);
    });
    expect(result.current.progress).toBe(frozen);
    expect(result.current.elapsedSec).toBe(1);
  });

  it("pauses and resumes from the same sentence", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.play();
      synth.start(1);
    });
    act(() => {
      result.current.pause();
    });
    expect(synth.pause).toHaveBeenCalled();
    expect(result.current.status).toBe("paused");
    expect(result.current.sentenceIndex).toBe(1);
    act(() => {
      vi.advanceTimersByTime(PAUSE_CHECK_MS);
    });
    act(() => {
      result.current.resume();
    });
    expect(synth.resume).toHaveBeenCalled();
    expect(result.current.status).toBe("playing");
    expect(result.current.sentenceIndex).toBe(1);
  });

  it("re-queues from the current sentence when the engine ignores pause()", () => {
    const synth = installSpeech([EN_IN]);
    synth.pauseWorks = false;
    const { result } = setup();
    act(() => {
      result.current.play();
      synth.start(1);
    });
    act(() => {
      result.current.pause();
    });
    act(() => {
      vi.advanceTimersByTime(PAUSE_CHECK_MS);
    });
    expect(synth.queue).toHaveLength(0); // cancelled
    act(() => {
      result.current.resume();
    });
    expect(synth.queue.map((u) => u.text)).toEqual(["Two?", "Three!"]);
    expect(result.current.status).toBe("playing");
    expect(result.current.sentenceIndex).toBe(1);
  });

  it("ignores pause() when idle and resume() when playing", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.pause();
    });
    expect(synth.pause).not.toHaveBeenCalled();
    act(() => {
      result.current.play();
    });
    act(() => {
      result.current.resume();
    });
    expect(synth.resume).not.toHaveBeenCalled();
  });

  it("restarts the current sentence at the new speed and remembers it", () => {
    const synth = installSpeech([EN_IN]);
    const { result, unmount } = setup();
    act(() => {
      result.current.play();
      synth.start(2);
    });
    act(() => {
      result.current.setRate(1);
    });
    expect(result.current.rate).toBe(1);
    expect(synth.queue.map((u) => [u.text, u.rate])).toEqual([["Three!", 1]]);
    expect(localStorage.getItem("dost.rate")).toBe("1");
    unmount();

    const again = setup();
    expect(again.result.current.rate).toBe(1);
  });

  it("changes speed while paused and re-queues on resume", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.play();
      synth.start(1);
    });
    act(() => {
      result.current.pause();
    });
    act(() => {
      result.current.setRate(0.8);
    });
    expect(synth.queue).toHaveLength(0);
    act(() => {
      result.current.resume();
    });
    expect(synth.queue.map((u) => [u.text, u.rate])).toEqual([
      ["Two?", 0.8],
      ["Three!", 0.8],
    ]);
  });

  it("only stores the speed when idle", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.setRate(0.8);
    });
    expect(result.current.rate).toBe(0.8);
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it("falls back to the default speed for a bad stored value", () => {
    installSpeech([EN_IN]);
    localStorage.setItem("dost.rate", "7");
    expect(setup().result.current.rate).toBe(DEFAULT_RATE);
  });

  it("stop() cancels and ignores late callbacks from the old queue", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.play();
    });
    const old = [...synth.queue];
    act(() => {
      result.current.stop();
    });
    expect(result.current.status).toBe("idle");
    act(() => {
      old[1].onstart?.({});
      old[2].onend?.({});
      old[2].onerror?.({ error: "synthesis-failed" });
    });
    expect(result.current.status).toBe("idle");
    expect(result.current.sentenceIndex).toBeNull();
  });

  it("cancels at once when the text or language changes", () => {
    const synth = installSpeech([EN_IN, HI_IN]);
    const { result, rerender } = setup();
    act(() => {
      result.current.play();
    });
    synth.cancel.mockClear();
    rerender({ t: HI_TEXT, l: "hi-IN" });
    expect(synth.cancel).toHaveBeenCalled();
    expect(result.current.status).toBe("idle");
    expect(result.current.voiceLabel).toBe("हिंदी आवाज़ (hi-IN)");
  });

  it("cancels on unmount (leaving the page)", () => {
    const synth = installSpeech([EN_IN]);
    const { result, unmount } = setup();
    act(() => {
      result.current.play();
    });
    synth.cancel.mockClear();
    unmount();
    expect(synth.cancel).toHaveBeenCalled();
  });

  it("stops when the tab is hidden, not when it is shown", () => {
    const synth = installSpeech([EN_IN]);
    const { result } = setup();
    act(() => {
      result.current.play();
    });
    const state = vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(result.current.status).toBe("playing");
    state.mockReturnValue("hidden");
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(result.current.status).toBe("idle");
    expect(synth.queue).toHaveLength(0);
  });

  it("reports a real voice error and resets, but ignores its own interruptions", () => {
    const synth = installSpeech([EN_IN]);
    const onError = vi.fn();
    const { result } = setup(EN_TEXT, "en-IN", onError);
    act(() => {
      result.current.play();
      synth.fail(0, "interrupted");
      synth.fail(0, "canceled");
    });
    expect(onError).not.toHaveBeenCalled();
    expect(result.current.status).toBe("playing");
    act(() => {
      synth.fail(0, "synthesis-failed");
    });
    expect(onError).toHaveBeenCalledOnce();
    expect(result.current.status).toBe("idle");
  });
});
