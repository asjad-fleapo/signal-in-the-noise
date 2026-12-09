import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { SupportSummary } from "@/types";

interface Props {
  support: SupportSummary;
  /** One muted line under the findings (spec 03); otherwise the bar and badges of spec 04. */
  compact?: boolean;
}

const SEGMENTS = [
  { key: "supported", cls: "bg-bull" },
  { key: "reworded", cls: "bg-dost" },
  { key: "opinion", cls: "bg-wait" },
  { key: "cut", cls: "bg-bear" },
] as const;

/** The verifier's totals straight from `Research.support`: never recounted in the client (spec 03 Logic 10). */
export default function SupportStrip({ support, compact = false }: Props) {
  const { t } = useLang();
  const words = {
    total: t("research.claims", { n: support.total }),
    supported: t("research.checked", { n: support.supported }),
    reworded: t("research.nReworded", { n: support.reworded }),
    opinion: t("research.nOpinion", { n: support.opinion }),
    cut: t("research.nCut", { n: support.cut }),
  };

  if (compact) {
    return (
      <div className="rounded-xl bg-mist px-3.5 py-2.5 flex items-center gap-2.5">
        <Icon id="i-search" className="w-5 h-5 text-dost flex-none" />
        <p className="text-[13px] num font-medium">
          <b className="font-extrabold">{words.total}</b> · <b className="text-bull-deep">{words.supported}</b> ·{" "}
          {words.reworded} · {words.opinion} · <b className="text-bear-deep">{words.cut}</b>
        </p>
      </div>
    );
  }
  return (
    <>
      <div className="mt-2.5 flex h-2.5 gap-[3px]" role="img" aria-label={t("research.stripAria", { ...support })}>
        {SEGMENTS.filter((s) => support[s.key] > 0).map((s) => (
          <span key={s.key} data-segment={s.key} className={`rounded-full ${s.cls}`} style={{ flex: support[s.key] }} />
        ))}
      </div>
      <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[14px] font-bold num">
        <span>{words.total}</span>
        <span className="text-muted" aria-hidden="true">
          ·
        </span>
        <span className="cs cs-ok text-[12.5px]!">✓ {words.supported}</span>
        <span className="cs cs-re text-[12.5px]!">↻ {words.reworded}</span>
        <span className="cs cs-op text-[12.5px]!">💭 {words.opinion}</span>
        <span className="cs cs-cut text-[12.5px]!">✂ {words.cut}</span>
      </p>
    </>
  );
}
