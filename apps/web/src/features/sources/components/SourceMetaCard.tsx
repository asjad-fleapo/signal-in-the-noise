import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Source } from "@/types";
import { HIDDEN_TRUST, istDateTime, joinList, shortSha } from "./doc";

interface Props {
  source: Source;
  /** Pages holding a highlight, for "· highlights on 4 and 7". */
  citedPages: number[];
  /** Copy the full 64-character fingerprint; the page shows the toast. */
  onCopy: (sha: string) => void;
}

const DT = "text-muted font-semibold";
const DD = "font-bold min-w-0";

/** "About this document" (spec 06 §3): trust badge and reason, publisher, dates, pages and the sha256 fingerprint. */
export default function SourceMetaCard({ source, citedPages, onCopy }: Props) {
  const { t, lang } = useLang();
  const flagged = HIDDEN_TRUST.has(source.trust);
  return (
    <section className="card p-3.5" aria-labelledby="source-meta-title">
      <div className="flex items-center justify-between gap-2">
        <h2 id="source-meta-title" className="text-[15px] font-extrabold">
          {t("sources.metaTitle")}
        </h2>
        <TrustBadge trust={source.trust} />
      </div>
      <p className="mt-2 text-[13px] leading-snug text-muted">
        <strong className="text-ink">{flagged ? t("sources.whyNot") : t("sources.whyTrust")}</strong>{" "}
        {source.trust_reason}
      </p>
      <dl className="mt-3 text-[13px] grid grid-cols-[100px_1fr] gap-y-1.5">
        <dt className={DT}>{t("sources.publisher")}</dt>
        <dd className={DD}>{source.publisher}</dd>
        <dt className={DT}>{t("sources.published")}</dt>
        <dd className={`${DD} num`}>{dateLong(source.published_at, lang)}</dd>
        <dt className={DT}>{t("sources.pages")}</dt>
        <dd className={`${DD} num`}>
          {source.pages ?? t("sources.webPage")}
          {source.pages !== null && citedPages.length > 0 && (
            <span className="text-muted font-semibold">
              {" · "}
              {t("sources.highlightsOn", { list: joinList(citedPages, t("sources.and")) })}
            </span>
          )}
        </dd>
        <dt className={DT}>{t("sources.fetched")}</dt>
        <dd className={`${DD} num`}>{istDateTime(source.fetched_at, lang)}</dd>
        <dt className={DT}>{t("sources.fingerprint")}</dt>
        <dd className={`${DD} flex items-center gap-1.5`}>
          <span className="font-mono text-[12.5px]" title={source.sha256}>
            sha256 {shortSha(source.sha256)}
          </span>
          <button
            type="button"
            className="text-dost w-7 h-7 -my-1 rounded-lg grid place-items-center hover:bg-dost-soft"
            aria-label={t("sources.copy")}
            onClick={() => {
              onCopy(source.sha256);
            }}
          >
            <Icon id="i-copy" className="w-4 h-4" />
          </button>
        </dd>
      </dl>
    </section>
  );
}
