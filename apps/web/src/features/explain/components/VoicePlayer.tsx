import { useEffect } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { SpeechStatus } from "../useSpeech";

interface Props {
  status: SpeechStatus;
  sentenceIndex: number | null;
  sentenceCount: number;
  /** 0..1 */
  progress: number;
  elapsedSec: number;
  totalSec: number;
  rate: number;
  voiceLabel: string;
  onToggle: () => void;
  onRate: () => void;
  onStop: () => void;
  /** With no Hindi voice: read the English card with an English voice instead. */
  onEnglish: () => void;
}

const SEC_PER_MIN = 60;
const PCT = 100;

/** "0:17" */
function clock(sec: number): string {
  return `${Math.floor(sec / SEC_PER_MIN)}:${String(sec % SEC_PER_MIN).padStart(2, "0")}`;
}

/** Typing into a field must not trigger the `L` shortcut. */
function inField(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/**
 * The card's voice player (spec 17 §3, spec 18 §3/§6): Listen / Pause / Resume, sentence status, clock, track,
 * voice label and speed. `L` toggles and Escape stops, unless focus is in a field. Nothing starts on its own.
 */
export default function VoicePlayer(p: Props) {
  const { t } = useLang();
  const { status, onToggle, onStop } = p;
  const active = status === "playing" || status === "paused";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || inField(e.target)) return;
      if (e.key === "l" || e.key === "L") {
        e.preventDefault();
        onToggle();
      } else if (e.key === "Escape" && active) {
        onStop();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [onToggle, onStop, active]);

  const position = { i: (p.sentenceIndex ?? 0) + 1, n: p.sentenceCount };
  let statusText = t("explain.idle");
  if (status === "playing") statusText = t("explain.playing", position);
  else if (status === "paused") statusText = t("explain.paused", position);
  else if (status === "loading") statusText = t("explain.loadingVoice");
  else if (status === "unavailable") statusText = t("explain.unavailable");
  else if (status === "no-voice") statusText = t("explain.noHindiVoice");

  const rate = p.rate.toFixed(1);
  const pct = Math.round(p.progress * PCT);
  const label =
    status === "playing" ? t("explain.pause") : status === "paused" ? t("explain.resume") : t("explain.listen");

  return (
    <div
      role="group"
      aria-label={t("explain.playerAria")}
      className={`mt-auto rounded-2xl border px-3 py-3 flex items-center gap-4 h-[76px] flex-none ${
        active ? "bg-dost-soft border-[#C9C5F7]" : "bg-cream border-line"
      }`}
    >
      {status === "unavailable" ? null : status === "no-voice" ? (
        <button
          type="button"
          className="btn-sec h-[52px] px-4 flex-none text-[15px] flex items-center gap-2"
          onClick={p.onEnglish}
        >
          <Icon id="i-speaker" className="w-5 h-5 text-dost" />
          {t("explain.listenEnglish")}
        </button>
      ) : (
        <button
          type="button"
          className="h-[52px] w-[148px] flex-none rounded-2xl bg-ink text-white font-extrabold text-[17px] flex items-center justify-center gap-2 disabled:opacity-60"
          onClick={onToggle}
          disabled={status === "loading"}
          aria-busy={status === "loading"}
          title={t("explain.listenTitle")}
          aria-keyshortcuts="L"
        >
          {status === "loading" ? (
            <span
              className="w-5 h-5 rounded-full border-[3px] border-white/40 border-t-white animate-spin"
              aria-hidden="true"
            />
          ) : (
            <Icon id={status === "playing" ? "i-pause" : "i-play"} className="w-5 h-5" />
          )}
          {label}
        </button>
      )}

      <div className="flex-1 min-w-0">
        <div className="flex justify-between gap-3 text-[13px] font-bold">
          <span
            className={`flex items-center gap-1.5 ${active ? "text-dost-deep" : "text-wait-deep"}`}
            aria-live="polite"
          >
            {status === "playing" ? (
              <span className="typing" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            ) : null}
            {statusText}
          </span>
          {status === "unavailable" || status === "no-voice" ? null : (
            <span className="num text-muted">
              {clock(p.elapsedSec)} / {clock(p.totalSec)}
            </span>
          )}
        </div>
        <div
          className="meter mt-1.5"
          role="progressbar"
          aria-label={t("explain.progressAria")}
          aria-valuemin={0}
          aria-valuemax={PCT}
          aria-valuenow={pct}
        >
          <span className="bg-dost" style={{ width: `${pct}%` }} />
        </div>
        {p.voiceLabel ? (
          <p className="mt-1.5 text-[13px] font-bold text-wait-deep flex items-center gap-1.5">
            <Icon id="i-speaker" className="w-4 h-4" />
            {p.voiceLabel}
          </p>
        ) : null}
      </div>

      {status === "unavailable" || status === "no-voice" ? null : (
        <button
          type="button"
          className="h-[44px] px-3.5 flex-none rounded-xl bg-white border border-line text-[14px] font-extrabold num"
          aria-label={t("explain.speedAria", { r: rate })}
          onClick={p.onRate}
        >
          {t("explain.speed", { r: rate })}
        </button>
      )}
    </div>
  );
}
