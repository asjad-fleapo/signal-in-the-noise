import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { ShockResult } from "@/types";

const BYTES_PER_KB = 1_024;
/** Server reasons shown under the badge: the first two, joined (spec 12 §4). */
const REASONS_SHOWN = 2;

function safeHost(url: string): string | null {
  try {
    return new URL(url).hostname;
  } catch {
    return null;
  }
}

/**
 * Column 1: the item exactly as the user sent it, locked. It is untrusted, so every field is a plain text
 * node; this is the only place on the result screen where its title (the claim) appears.
 */
export default function ShockItemCard({ result }: { result: ShockResult }) {
  const { t, lang } = useLang();
  const { item } = result;
  const time = istShort(item.received_at, lang);
  const domain = item.url ? safeHost(item.url) : null;
  const origin = item.file_name
    ? "shockResult.originFile"
    : item.url
      ? "shockResult.originLink"
      : "shockResult.originText";
  const reasons = item.reasons
    .slice(0, REASONS_SHOWN)
    .map((r) => r.text)
    .join(" · ");
  const page = item.injection?.page ?? null;
  const status =
    result.outcome === "quarantined"
      ? page !== null
        ? t("shockResult.quarantinedPage", { page })
        : t("shockResult.quarantinedAll")
      : result.outcome === "changed"
        ? item.used_in_research
          ? t("shockResult.usedInResearch")
          : null
        : t("shockResult.keptOut");

  return (
    <div className="rounded-[22px] bg-mist border border-[#E1DCEB] p-4 text-[13px]" aria-readonly="true">
      <p className="flex items-center justify-between gap-2 font-semibold text-muted">
        <span className="min-w-0 truncate">{t(origin, { time })}</span>
        <span
          className="flex-none flex items-center gap-1 font-extrabold text-wait-deep"
          title={t("shockResult.lockedTip", { time })}
        >
          <Icon id="i-lock" className="w-3.5 h-3.5" />
          {t("shockResult.locked")}
          <span className="sr-only">. {t("shockResult.lockedTip", { time })}</span>
        </span>
      </p>
      {item.file_name ? (
        <div className="mt-2.5 flex items-center gap-3 rounded-2xl bg-white border border-line p-2.5">
          <span className="w-9 h-11 rounded-md bg-bear-soft text-bear-deep grid place-items-center flex-none">
            <Icon id="i-doc" className="w-5 h-5" />
          </span>
          <span className="min-w-0">
            <span className="block text-[15px] font-bold truncate">{item.file_name}</span>
            <span className="block text-muted font-semibold">
              {item.file
                ? t("shockResult.fileMeta", {
                    pages: item.file.pages,
                    kb: Math.round(item.file.bytes / BYTES_PER_KB),
                  })
                : t("shockResult.fileMetaBare")}
            </span>
          </span>
        </div>
      ) : (
        <p className="mt-2 text-[16px] font-bold leading-snug line-clamp-3 break-words" lang="en" dir="auto">
          “{item.title}”
        </p>
      )}
      {domain && <p className="mt-1.5 font-semibold text-dost-deep truncate">{domain}</p>}
      <p className="mt-1.5 font-semibold text-muted break-words">
        {item.claimed_source
          ? t("shockResult.sourceGiven", { source: item.claimed_source })
          : t("shockResult.sourceNone")}
      </p>
      <div className="mt-2.5">
        <TrustBadge trust={item.trust} />
      </div>
      {reasons && (
        <p className="mt-1.5 font-semibold leading-snug line-clamp-2" lang="en">
          {reasons}
        </p>
      )}
      <p className="mt-2.5 font-extrabold text-muted">
        {item.tickers.length > 1 ? t("shockResult.stocksTouches") : t("shockResult.stockNames")}
      </p>
      {item.tickers.length > 0 ? (
        <ul className="mt-1 flex flex-wrap gap-1.5">
          {item.tickers.map((ticker) => (
            <li key={ticker} className="rounded-full bg-dost-soft text-dost-deep px-2.5 py-0.5 font-bold">
              {ticker}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 font-semibold">{t("shockResult.noStock")}</p>
      )}
      {status && <p className="mt-2.5 font-bold text-ink leading-snug">{status}</p>}
      <p className="mt-1.5 text-[12px] font-semibold text-muted">{t("shockResult.feedItem", { id: item.id })}</p>
    </div>
  );
}
