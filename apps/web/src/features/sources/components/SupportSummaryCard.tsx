import { useLang } from "@/i18n";
import { SUPPORT_LABELS } from "@/i18n/labels";
import type { SupportSummary } from "@/types";

interface Props {
  support: SupportSummary;
}

/** Bar segments in spec order (06 Logic 8): green supported, indigo reworded, red cut. */
const SEGMENTS = [
  { key: "supported", fill: "bg-bull" },
  { key: "reworded", fill: "bg-dost" },
  { key: "cut", fill: "bg-bear" },
] as const;

/** "Does it back what we said?" (spec 06 §3): how the verifier judged every claim that cites this document. */
export default function SupportSummaryCard({ support }: Props) {
  const { t } = useLang();
  const n = support.total;
  const width = (v: number) => (n > 0 ? `${String((v / n) * 100)}%` : "0%");
  const badge = (key: "supported" | "reworded" | "cut", text: string) => (
    <span className={`cs ${SUPPORT_LABELS[key].tone}`}>
      <span aria-hidden="true">{SUPPORT_LABELS[key].glyph}</span>
      {text}
    </span>
  );
  return (
    <section className="card p-3.5" aria-labelledby="source-support-title">
      <h2 id="source-support-title" className="text-[15px] font-extrabold">
        {t("sources.summaryTitle")}
      </h2>
      <p className="mt-1 text-[13px] text-muted leading-snug">
        {n === 1 ? t("sources.summaryLineOne") : t("sources.summaryLine", { n })}
      </p>
      <div
        className="mt-2.5 flex h-2.5 rounded-full overflow-hidden bg-mist"
        role="img"
        aria-label={t("sources.summaryBar", { ok: support.supported, n })}
      >
        {SEGMENTS.map((s) => (
          <span key={s.key} className={s.fill} style={{ width: width(support[s.key]) }} />
        ))}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {badge("supported", t("sources.checked", { n: support.supported }))}
        {badge("reworded", t("sources.reworded", { n: support.reworded }))}
        {badge("cut", t("sources.cut", { n: support.cut }))}
      </div>
    </section>
  );
}
