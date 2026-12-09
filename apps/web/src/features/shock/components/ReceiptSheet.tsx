import { Link } from "react-router";
import Sheet from "@/components/ui/Sheet";
import { useLang } from "@/i18n";
import type { Receipt } from "@/types";

interface Props {
  /** The receipt to show, or null when the drawer is closed. */
  receipt: Receipt | null;
  onClose: () => void;
}

/** The drawer a new receipt chip opens (`?receipt=S7`): the quote, in plain words, and where it came from. */
export default function ReceiptSheet({ receipt, onClose }: Props) {
  const { t, lang } = useLang();
  return (
    <Sheet
      open={receipt !== null}
      onClose={onClose}
      title={receipt?.chip ?? ""}
      kicker={receipt ? t("shock.receiptKicker", { label: receipt.label }) : undefined}
    >
      {receipt && (
        <div className="flex flex-col gap-4 text-[15px]">
          <div>
            <p className="text-[12.5px] font-extrabold text-muted uppercase tracking-wide">{t("shock.receiptQuote")}</p>
            <blockquote className="mt-1 font-semibold leading-relaxed">
              <mark className="hl">{receipt.passage.quote}</mark>
            </blockquote>
          </div>
          <div>
            <p className="text-[12.5px] font-extrabold text-muted uppercase tracking-wide">{t("shock.receiptPlain")}</p>
            <p className="mt-1 font-medium">{receipt.plain[lang]}</p>
          </div>
          <div>
            <p className="text-[12.5px] font-extrabold text-muted uppercase tracking-wide">{t("shock.receiptFrom")}</p>
            <p className="mt-1 font-bold">{receipt.source.title}</p>
            <p className="text-[13px] text-muted font-semibold">
              {receipt.source.publisher} · {receipt.source.domain}
            </p>
          </div>
          <Link to={`/sources/${receipt.source.id}`} className="btn-sec h-11 px-4 inline-flex items-center self-start">
            {t("shock.openSource")}
          </Link>
        </div>
      )}
    </Sheet>
  );
}
