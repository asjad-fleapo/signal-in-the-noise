import { Icon } from "@/components/ui/Sprite";

export type PillTone = "ready" | "running" | "warn" | "stopped" | "done";

const TONE: Record<PillTone, { box: string; dot: string }> = {
  ready: { box: "bg-bull-soft text-bull-deep", dot: "bg-bull" },
  running: { box: "bg-coral-soft text-coral-deep", dot: "bg-coral animate-pulse" },
  warn: { box: "bg-skep-soft text-skep-deep", dot: "bg-skep" },
  stopped: { box: "bg-bear-soft text-bear-deep", dot: "bg-bear" },
  done: { box: "bg-dost-soft text-dost-deep", dot: "bg-dost" },
};

interface Props {
  /** "Market Shock" or "Market Shock · check shk_0003": part of the heading, so the page is named. */
  eyebrow: string;
  lead: string;
  /** Second sentence, in coral. */
  tail: string;
  pill: { tone: PillTone; text: string };
}

/** Header of frames 10–11: eyebrow + 28 px title, and the status pill (`role="status"`, icon or dot + words). */
export default function ShockHeader({ eyebrow, lead, tail, pill }: Props) {
  const tone = TONE[pill.tone];
  return (
    <div className="flex items-end justify-between gap-4 h-[56px] flex-none">
      <h1 className="text-[28px] font-extrabold tracking-tight leading-tight min-w-0">
        <span className="eyebrow !text-[12.5px] flex items-center gap-1.5">
          <Icon id="t-shock" className="w-3.5 h-3.5" />
          {eyebrow}
        </span>
        <span className="block truncate">
          {lead} <span className="text-coral-deep">{tail}</span>
        </span>
      </h1>
      <span
        role="status"
        className={`h-9 px-3.5 rounded-full text-[13.5px] font-extrabold flex items-center gap-2 whitespace-nowrap flex-none ${tone.box}`}
      >
        {pill.tone === "warn" ? (
          <Icon id="i-warn" className="w-4 h-4" />
        ) : (
          <span className={`w-2.5 h-2.5 rounded-full motion-reduce:animate-none ${tone.dot}`} aria-hidden="true" />
        )}
        {pill.text}
      </span>
    </div>
  );
}
