import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

interface Props {
  /** "Press release · Monetary policy", or the domain for a typed link. */
  title: string;
  /** Claimed domain; never shown as checked, even for rbi.org.in (spec 09 Logic 8). */
  domain: string | null;
  /** Short tile text ("RBI"). */
  badge: string;
  /** White row on the grey locked card, cream in the composer. */
  onGrey?: boolean;
}

/** Where the item says it came from. It is a claim until step 3 checks it, so it never carries a tick. */
export default function LinkPreview({ title, domain, badge, onGrey = false }: Props) {
  const { t } = useLang();
  return (
    <div
      className={`h-14 rounded-2xl border border-line px-3 flex items-center gap-3 ${onGrey ? "bg-white" : "bg-cream"}`}
    >
      <span
        className="w-9 h-9 rounded-xl bg-[#0B3B6F] text-white grid place-items-center text-[12.5px] font-extrabold flex-none"
        aria-hidden="true"
      >
        {badge}
      </span>
      <div className="min-w-0">
        <p className="text-[14px] font-bold truncate">{title}</p>
        <p className="text-[12.5px] text-muted font-medium truncate">
          {domain ? `${domain} · ${t("shock.linkNotChecked")}` : t("shock.linkNotChecked")}
        </p>
      </div>
      <Icon id="i-link" className="w-4 h-4 ml-auto text-muted flex-none" />
    </div>
  );
}
