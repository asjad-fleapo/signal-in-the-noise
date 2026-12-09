import AgentAvatar from "@/components/ui/AgentAvatar";
import ReceiptChip from "@/components/ui/ReceiptChip";
import { useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { Receipt, Verdict } from "@/types";

interface Props {
  verdict: Verdict;
  receipts: Receipt[];
  runId: number;
  generatedAt: string;
  activeReceipt: string | null;
  onReceipt: (label: string) => void;
}

/** The Judge's thesis on the indigo card, with its receipts (spec 04 §3, left 1). */
export default function VerdictCard({ verdict, receipts, runId, generatedAt, activeReceipt, onReceipt }: Props) {
  const { t, lang } = useLang();
  const cited = verdict.receipts.flatMap((label) => receipts.filter((r) => r.label === label));
  const time = istShort(generatedAt, lang).split(", ")[1] ?? "";
  return (
    <section
      className="rounded-card p-6 text-white relative overflow-hidden bg-[linear-gradient(150deg,#4F46E5,#3730A3)]"
      aria-labelledby="verdict-title"
    >
      <div className="flex items-center gap-3">
        <AgentAvatar agent="judge" size={44} className="rounded-full ring-2 ring-white/40" />
        <div>
          <h2 id="verdict-title" className="font-extrabold text-[19px] leading-tight">
            {t("research.verdictTitle")}
          </h2>
          <p className="text-[12.5px] text-white/80 font-semibold">{t("research.verdictSub", { id: runId, time })}</p>
        </div>
      </div>
      <blockquote className="mt-3.5 text-[20px] leading-snug font-semibold max-w-[540px]">“{verdict.text}”</blockquote>
      {cited.length > 0 && (
        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold tracking-[.02em] text-white/80 uppercase">
            {t("research.whyThis")}
          </span>
          {cited.map((r) => (
            <ReceiptChip
              key={r.label}
              label={r.label}
              chip={r.chip}
              isNew={r.is_new}
              size="lg"
              active={activeReceipt === r.label}
              onOpen={onReceipt}
            />
          ))}
        </div>
      )}
    </section>
  );
}
