import { useLang } from "@/i18n";
import { pct } from "@/lib/format";
import { fallScale, fallWidth } from "./stressModel";

interface Props {
  beforePct: number;
  /** The same what-if after the de-risk plan; null hides the second bar (no plan, or the API has none). */
  afterPct: number | null;
  stopPct: number;
  breaches: boolean;
}

/**
 * Two bars on a 0 to −10% scale (wider for bigger falls) crossed by one labelled stop mark (spec 16 Logic 5).
 * Each bar has its words above it, so the colour is never the only signal.
 */
export default function FallBar({ beforePct, afterPct, stopPct, breaches }: Props) {
  const { t } = useLang();
  const scale = fallScale(beforePct, afterPct ?? 0, stopPct);
  const stopAt = fallWidth(stopPct, scale);
  const stop = pct(stopPct, 0);
  const sentence = [
    t("portfolio.barAria", { pct: pct(beforePct), stop }),
    afterPct !== null ? t("portfolio.barAriaAfter", { pct: pct(afterPct) }) : "",
  ]
    .join(" ")
    .trim();
  const bars = [
    {
      label:
        afterPct !== null
          ? t("portfolio.barBefore", { pct: pct(beforePct) })
          : t("portfolio.barThis", { pct: pct(beforePct) }),
      width: fallWidth(beforePct, scale),
      cls: breaches ? "bg-bear" : "bg-dost",
    },
    ...(afterPct !== null
      ? [{ label: t("portfolio.barAfter", { pct: pct(afterPct) }), width: fallWidth(afterPct, scale), cls: "bg-bull" }]
      : []),
  ];
  return (
    <div className="relative mt-8" role="img" aria-label={sentence}>
      <span
        className="absolute -top-[24px] text-[12px] font-extrabold text-bear-deep bg-bear-soft rounded-md px-1.5 py-0.5 -translate-x-1/2 whitespace-nowrap"
        style={{ left: `${String(stopAt)}%` }}
      >
        {t("portfolio.barStop", { stop })}
      </span>
      <div className="relative space-y-1">
        {bars.map((b) => (
          <div key={b.label}>
            <p className="text-[12px] font-extrabold num leading-4">{b.label}</p>
            <div className="relative h-[14px] rounded-full bg-[#EFEBF6]">
              <span
                className={`absolute left-0 top-0 bottom-0 rounded-full ${b.cls}`}
                style={{ width: `${String(b.width)}%` }}
              />
            </div>
          </div>
        ))}
        <i className="absolute w-[3px] rounded bg-ink -top-1 -bottom-1" style={{ left: `${String(stopAt)}%` }} />
      </div>
      <div className="flex justify-between text-[12px] font-bold text-muted num mt-1">
        <span>0%</span>
        <span>{pct(-scale / 2, 0)}</span>
        <span>{pct(-scale, 0)}</span>
      </div>
    </div>
  );
}
