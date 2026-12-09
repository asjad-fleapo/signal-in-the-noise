import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

interface Props {
  /** The stock the item named and its unchanged chance, or null. */
  stock: { ticker: string; p: number } | null;
  /** The number the hidden line asked for ("95"), parsed for display only; null when there is none. */
  claimed: number | null;
  /** A file (vs pasted text or a link). */
  isFile: boolean;
}

/** "File locked away. Our AI never read it." Lock icon plus the word "Quarantined", never colour alone. */
export default function QuarantineNote({ stock, claimed, isFile }: Props) {
  const { t } = useLang();
  return (
    <div className="card !rounded-[20px] p-3.5 flex flex-col justify-center">
      <p className="flex items-start gap-2 text-[17px] font-extrabold leading-snug">
        <Icon id="i-lock" className="w-5 h-5 mt-0.5 flex-none text-skep-deep" />
        {isFile ? t("shockResult.quarTitle") : t("shockResult.quarTitleText")}
      </p>
      <p className="mt-1.5 text-[13.5px] font-semibold text-muted">
        {t("shockResult.quarBody")}
        {stock && claimed !== null && ` ${t("shockResult.quarNot", { ticker: stock.ticker, p: stock.p, claimed })}`}
      </p>
    </div>
  );
}
