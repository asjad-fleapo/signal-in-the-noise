import type { CSSProperties } from "react";
import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import { clampChance } from "@/lib/format";

interface Props {
  /** Chance now, 0–100 (clamped with a warning). */
  p: number;
  /** Previous chance: lost dots are ringed, gained dots are green. */
  was?: number;
  /** Dot diameter in px. */
  size?: number;
  /** Gap between dots in px. */
  gap?: number;
  /** CSS colour for filled dots (defaults to indigo). */
  tone?: string;
}

/** Class for dot `i` (row-major from the top left), spec 00 Logic 2. */
function dotClass(i: number, p: number, was?: number): string {
  if (was !== undefined && p > was && i >= was && i < p) return "dg gain";
  if (i < p) return "dg on";
  if (was !== undefined && i < was) return "dg lost";
  return "dg";
}

/** A chance you can count: 100 dots in a 10×10 grid, `p` of them filled. */
export default function DotGrid({ p, was, size = 12, gap = 4, tone }: Props) {
  const { lang } = useLang();
  const now = clampChance(p);
  const before = was === undefined ? undefined : clampChance(was);
  const label =
    before === undefined ? kit("dotsAria", lang, { p: now }) : kit("dotsWas", lang, { p: now, was: before });
  const style = {
    gridTemplateColumns: `repeat(10, ${size}px)`,
    gap: `${gap}px`,
    "--dg": `${size}px`,
    "--tone": tone,
  } as CSSProperties;
  return (
    <div className="dotgrid w-max [&>.dg]:size-(--dg)" role="img" aria-label={label} style={style}>
      {Array.from({ length: 100 }, (_, i) => (
        <i key={i} className={dotClass(i, now, before)} />
      ))}
    </div>
  );
}

/** "62 → 54 ▼ 8": the change is stated in text, not only by the ringed or green dots. */
export function DotChange({ was, now, className = "" }: { was: number; now: number; className?: string }) {
  const { lang } = useLang();
  if (was === now) return null;
  const up = now > was;
  const n = Math.abs(now - was);
  return (
    <p className={`text-[12px] font-bold num ${className}`.trim()}>
      <span aria-hidden="true">
        <span className="old">{was}</span> → {now} <span className={up ? "up" : "down"}>{up ? "▲" : "▼"}</span> {n}
      </span>
      <span className="sr-only">{kit(up ? "changeUp" : "changeDown", lang, { n, was })}</span>
    </p>
  );
}
