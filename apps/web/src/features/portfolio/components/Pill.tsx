import { Icon } from "@/components/ui/Sprite";

export type PillTone = "ok" | "near" | "over";

const TONE: Record<PillTone, { box: string; dot: string; icon: string }> = {
  ok: { box: "bg-bull-soft text-bull-deep", dot: "bg-bull", icon: "i-check" },
  near: { box: "bg-skep-soft text-skep-deep", dot: "bg-skep", icon: "i-tri" },
  over: { box: "bg-bear-soft text-bear-deep", dot: "bg-bear", icon: "i-x" },
};

interface Props {
  tone: PillTone;
  children: string;
  className?: string;
}

/** A state pill: an icon and a word on a soft fill (`-deep` text on `-soft` meets AA), never colour alone. */
export default function Pill({ tone, children, className = "" }: Props) {
  const s = TONE[tone];
  return (
    <span
      className={`inline-flex items-center gap-[5px] rounded-full pl-1 pr-2.5 py-0.5 text-[12.5px] font-extrabold whitespace-nowrap ${s.box} ${className}`.trim()}
    >
      <i className={`grid place-items-center w-[18px] h-[18px] rounded-full text-white ${s.dot}`} aria-hidden="true">
        <Icon id={s.icon} className="w-3 h-3" />
      </i>
      {children}
    </span>
  );
}
