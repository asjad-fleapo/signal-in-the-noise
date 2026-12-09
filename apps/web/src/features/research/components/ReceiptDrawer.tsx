import { Link } from "react-router";
import Sheet from "@/components/ui/Sheet";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Research, Source } from "@/types";
import { claimsCiting, isOfficial } from "./logic";
import PassageQuote from "./PassageQuote";
import ReceiptClaims from "./ReceiptClaims";

interface Props {
  /** The label from the URL ("S1"); shown at once, even while the research loads. */
  label: string;
  /** Null while the research is still loading. */
  research: Research | null;
  onClose: () => void;
  onGo: (label: string) => void;
}

const KIND = {
  filing: "research.kindFiling",
  rbi: "research.kindRbi",
  news: "research.kindNews",
  prices: "research.kindPrices",
  transcript: "research.kindTranscript",
  user: "research.kindUser",
} as const satisfies Record<Source["kind"], string>;

/** The receipt drawer (spec 05): the exact highlighted line, plain words, the claims using it, and a pager. */
export default function ReceiptDrawer({ label, research, onClose, onGo }: Props) {
  const { t, lang } = useLang();
  const all = research?.receipts ?? [];
  const i = all.findIndex((r) => r.label === label);
  const receipt = i >= 0 ? all[i] : null;
  const prev = i > 0 ? all[i - 1].label : undefined;
  const next = i >= 0 && i < all.length - 1 ? all[i + 1].label : undefined;
  const kicker = t("research.receiptKicker", { label });

  if (!research || receipt === null) {
    return (
      <Sheet open onClose={onClose} title={kicker}>
        <div className="space-y-3" aria-busy="true">
          <Skeleton h={22} w="70%" />
          <Skeleton h={14} w="50%" decorative />
          <Skeleton h={90} decorative />
          <Skeleton h={48} decorative />
        </div>
      </Sheet>
    );
  }

  const { source, passage } = receipt;
  const meta = [
    t(KIND[source.kind]),
    dateLong(source.published_at, lang),
    passage.page === null ? null : t("research.page", { n: passage.page }),
    source.domain,
  ].filter(Boolean);
  const official = isOfficial(source);
  if (!official && source.trust !== "verified") console.warn("receipt from an unverified source", source.id);

  return (
    <Sheet open onClose={onClose} title={source.title} kicker={kicker}>
      <div className="flex flex-col">
        <div className="flex flex-wrap items-center gap-2">
          {official ? (
            <span className="tb tb-ok">
              <span className="ic">
                <Icon id="i-check" />
              </span>
              {t("research.officialSource")}
            </span>
          ) : (
            <TrustBadge trust={source.trust} />
          )}
          {receipt.is_new && (
            <span className="rounded-full bg-coral-soft text-coral-deep text-[11px] font-extrabold px-2 py-0.5">
              {t("research.newPill")}
            </span>
          )}
        </div>
        <p className="mt-1.5 text-[13px] text-muted">{meta.join(" · ")}</p>
        {research.status === "stale" && (
          <p className="mt-2 text-[12.5px] font-semibold text-skep-deep">
            {t("research.drawerStale", { id: research.run_id })}
          </p>
        )}
        <div className="mt-3 rounded-2xl border border-line p-4">
          <p className="text-[11px] font-extrabold tracking-[.08em] uppercase text-muted">
            {passage.page === null ? t("research.exactLine") : t("research.exactLinePage", { n: passage.page })}
          </p>
          <div className="mt-1.5">
            <PassageQuote
              text={passage.text}
              quote={passage.quote}
              quoteStart={passage.quote_start}
              quoteEnd={passage.quote_end}
            />
          </div>
        </div>
        <p className="mt-3 rounded-2xl bg-dost-soft px-4 py-3 text-[15px]">
          <b>{t("research.plainWords")}</b> {receipt.plain[lang]}
        </p>
        <ReceiptClaims claims={claimsCiting(research, label)} />
        <div className="mt-4 space-y-2">
          <Link
            to={`/sources/${encodeURIComponent(source.id)}?ticker=${encodeURIComponent(research.ticker)}&receipt=${encodeURIComponent(label)}`}
            className="btn-pri h-12 flex items-center justify-center gap-2 text-[15px]"
          >
            {t("research.openDocument")}
            <Icon id="i-arrow" className="w-4 h-4" />
          </Link>
          {source.url && (
            <a
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-sec h-11 flex items-center justify-center gap-2 text-[14px]"
            >
              {t("research.openOn", { domain: source.domain })}
              <Icon id="i-ext" className="w-4 h-4" />
            </a>
          )}
        </div>
        <nav className="mt-3 flex items-center justify-between text-[13px] font-bold" aria-label={kicker}>
          <button
            type="button"
            className="btn-ghost min-h-11 px-3 disabled:text-muted disabled:opacity-60"
            disabled={!prev}
            onClick={() => prev && onGo(prev)}
          >
            {t("research.previous")}
          </button>
          <span className="text-muted num">{t("research.pager", { i: i + 1, n: all.length })}</span>
          <button
            type="button"
            className="btn-ghost min-h-11 px-3 disabled:text-muted disabled:opacity-60"
            disabled={!next}
            onClick={() => next && onGo(next)}
          >
            {next ? t("research.next", { label: next }) : t("research.nextPlain")}
          </button>
        </nav>
      </div>
    </Sheet>
  );
}
