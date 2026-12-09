import { useLang } from "@/i18n";
import { Icon } from "@/components/ui/Sprite";

/** One-line error inside a single card, with "Try again" (spec 02 §6): the other cards are unaffected. */
export default function CardError({ message, onRetry }: { message: string; onRetry: () => void }) {
  const { t } = useLang();
  return (
    <div className="flex items-center gap-2 text-[13.5px] font-semibold" role="alert">
      <Icon id="i-warn" className="w-4 h-4 text-bear flex-none" />
      <span className="flex-1">{message}</span>
      <button type="button" className="btn-sec h-8 px-3 !rounded-xl text-[13px]" onClick={onRetry}>
        {t("home.tryAgain")}
      </button>
    </div>
  );
}
