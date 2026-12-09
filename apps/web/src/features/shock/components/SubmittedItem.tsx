import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { FeedItem } from "@/types";
import LinkPreview from "./LinkPreview";

interface Props {
  item: FeedItem;
  locked: boolean;
}

/** How the item reached us, in words: "Pasted text · says it is from rbi.org.in". */
function sentAs(item: FeedItem, t: ReturnType<typeof useLang>["t"]): string {
  const kind = item.file_name ? t("shock.sentPdf") : item.url ? t("shock.sentLink") : t("shock.sentText");
  return item.claimed_source ? `${kind} · ${t("shock.sentFrom", { source: item.claimed_source })}` : kind;
}

/**
 * What the user sent, read-only for the whole run. Every field is untrusted and rendered as plain text
 * (React escapes it); nothing on this page uses raw HTML (spec 11 Logic 9).
 */
export default function SubmittedItem({ item, locked }: Props) {
  const { t } = useLang();
  const domain = item.url ? safeHost(item.url) : null;
  return (
    <div className="rounded-[22px] bg-mist border border-[#E1DCEB] p-4" aria-readonly="true">
      {locked && (
        <p className="text-[13px] font-extrabold text-wait-deep flex items-center gap-1.5">
          <Icon id="i-lock" className="w-4 h-4" />
          {t("shock.locked")}
        </p>
      )}
      <p className="mt-2 text-[20px] font-bold leading-snug line-clamp-4 break-words">{item.title}</p>
      {item.file_name && item.file && (
        <p className="mt-1 text-[13px] font-semibold text-muted">
          {t("shock.fileChip", { name: item.file_name, pages: item.file.pages })}
        </p>
      )}
      {domain && (
        <div className="mt-3">
          <LinkPreview title={item.url ?? domain} domain={domain} badge={domain.slice(0, 3).toUpperCase()} onGrey />
        </div>
      )}
      <p className="mt-2.5 text-[13px] font-semibold text-muted">{sentAs(item, t)}</p>
    </div>
  );
}

function safeHost(url: string): string | null {
  try {
    return new URL(url).hostname;
  } catch {
    return null;
  }
}
