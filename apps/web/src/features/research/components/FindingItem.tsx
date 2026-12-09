import ReceiptChip from "@/components/ui/ReceiptChip";
import { Icon } from "@/components/ui/Sprite";
import SupportBadge from "@/components/ui/SupportBadge";
import { useLang } from "@/i18n";
import type { Claim, Receipt } from "@/types";
import { claimReceipts, shownSupport } from "./logic";

interface Props {
  claim: Claim;
  receipts: Receipt[];
  activeReceipt: string | null;
  onReceipt: (label: string) => void;
}

const MARK: Record<Claim["support"], { cls: string; icon: string | null }> = {
  supported: { cls: "bg-bull-soft text-bull-deep", icon: "i-tri-up" },
  reworded: { cls: "bg-dost-soft text-dost-deep", icon: "i-refresh" },
  opinion: { cls: "bg-wait-soft text-wait-deep", icon: null },
  cut: { cls: "bg-bear-soft text-bear-deep", icon: "i-scissors" },
};

/** One finding: icon, text, the verifier's badge, its receipts or the reason it has none (spec 03 Logic 3-7). */
export default function FindingItem({ claim, receipts, activeReceipt, onReceipt }: Props) {
  const { t } = useLang();
  const support = shownSupport(claim);
  const chips = claimReceipts(claim, support, receipts);
  const mark = MARK[support];
  return (
    <li className="flex gap-3" id={claim.id}>
      <span
        className={`mt-0.5 size-6 rounded-full grid place-items-center flex-none text-[12px] ${mark.cls}`}
        aria-hidden="true"
      >
        {mark.icon ? <Icon id={mark.icon} className="w-3.5 h-3.5" /> : "💭"}
      </span>
      <div className="min-w-0">
        {support === "cut" ? (
          <p className="text-[14.5px] leading-snug font-medium text-muted">
            <del className="decoration-bear/70 decoration-2">{claim.original_text ?? claim.text}</del>
          </p>
        ) : (
          <p className="text-[14.5px] leading-snug font-medium">{claim.text}</p>
        )}
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <SupportBadge support={support} />
          {chips.map((r) => (
            <ReceiptChip
              key={r.label}
              label={r.label}
              chip={r.chip}
              isNew={r.is_new}
              active={activeReceipt === r.label}
              onOpen={onReceipt}
            />
          ))}
          {support === "opinion" && (
            <span className="text-[12px] text-muted font-medium">{t("research.opinionNote")}</span>
          )}
          {support === "cut" && <span className="text-[12px] text-muted font-medium">{t("research.cutNote")}</span>}
        </div>
        {support === "reworded" && claim.original_text && (
          <p className="mt-1 text-[12px] text-muted font-medium leading-snug">
            {t("research.reworded", { text: claim.original_text })} {claim.support_note}
          </p>
        )}
      </div>
    </li>
  );
}
