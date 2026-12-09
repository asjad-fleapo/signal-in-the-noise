import { Link } from "react-router";
import CheckLine from "@/components/ui/CheckLine";
import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import { TRUST_LABELS, type CheckState } from "@/i18n/labels";
import type { FeedItem } from "@/types";
import { ORIGIN_WORDS, arrivedAt, domainOf, reasonSentence, shockLink } from "./feed";

const MAX_CHECKS = 4;
const MAX_TICKERS = 3;

function checkState(ok: boolean | null): CheckState {
  return ok === true ? "ok" : ok === false ? "fail" : "pending";
}

/** "Used in research" (linked to the stock's research) only for a verified item research read; else a lock. */
function UsedTag({ item }: { item: FeedItem }) {
  const { t } = useLang();
  if (!item.used_in_research || item.trust !== "verified") {
    return (
      <span className="text-[12.5px] font-extrabold text-muted inline-flex items-center gap-1">
        <Icon id="i-lock" className="w-3.5 h-3.5" />
        {item.trust === "unverified" ? t("news.onHoldTag") : t("news.keptOutTag")}
      </span>
    );
  }
  const words = (
    <>
      <Icon id="i-check" className="w-3.5 h-3.5" />
      {t("news.usedTag")}
    </>
  );
  const ticker = item.tickers.at(0);
  const look = "text-[12.5px] font-extrabold text-bull-deep inline-flex items-center gap-1";
  return ticker ? (
    <Link to={`/research/${encodeURIComponent(ticker)}`} className={`${look} underline`}>
      {words}
    </Link>
  ) : (
    <span className={look}>{words}</span>
  );
}

interface Props {
  item: FeedItem;
  /** Clock for "Today HH:mm"; tests pass a fixed one. */
  now?: Date;
}

/**
 * One feed item (spec 08 §3.3): badge + when, title + where from, the reason and its checks, tickers and
 * whether research used it. Every field is untrusted text and is rendered as text only. Never shows
 * `injection.hidden_text`, and never links an item that research did not use to a source.
 */
export default function FeedRow({ item, now }: Props) {
  const { t, lang } = useLang();
  const when = arrivedAt(item.received_at, lang, now);
  const domain = domainOf(item.url);
  const rawTitle = item.file_name ?? item.title;
  // Fakes are quoted so a photo of the screen never reads as us reporting the claim (spec 08 §8).
  const title = item.trust === "rejected" ? `“${rawTitle}”` : rawTitle;
  const where = item.claimed_source ?? domain;
  const reason = reasonSentence(item);
  const shock = shockLink(item);
  const extra = item.tickers.length - MAX_TICKERS;

  return (
    <article
      aria-label={`${TRUST_LABELS[item.trust].label[lang]}: ${rawTitle}`}
      className="card !rounded-[20px] px-4 py-3 grid grid-cols-[212px_282px_1fr_168px] gap-4 items-start min-h-[86px]"
    >
      <div className="min-w-0">
        <TrustBadge trust={item.trust} />
        <p className="mt-1.5 text-[12.5px] font-semibold text-muted">
          {"today" in when ? t("news.today", { time: when.today }) : when.date} · {t(ORIGIN_WORDS[item.origin])}
        </p>
      </div>

      <div className="min-w-0">
        <h3 className="text-[15px] font-bold leading-snug line-clamp-2" title={rawTitle}>
          {item.file_name && <Icon id="i-doc" className="inline w-4 h-4 mr-1 align-[-2px]" />}
          {title}
        </h3>
        <p className="mt-0.5 text-[12.5px] text-muted font-medium truncate">
          {item.file_name ? (
            t("news.uploaded")
          ) : domain && item.trust === "verified" && item.url ? (
            <a
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-bold text-ink underline inline-flex items-center gap-1"
            >
              {domain}
              <Icon id="i-ext" className="w-3 h-3" />
            </a>
          ) : (
            <b className="text-ink">{where ?? t("news.unknownSource")}</b>
          )}
          {item.claimed_source && domain && item.trust === "verified" && <> · {item.claimed_source}</>}
        </p>
      </div>

      <div className="min-w-0">
        {reason && <p className="text-[13.5px] font-bold leading-snug">{reason}</p>}
        {item.reasons.length > 0 && (
          <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-0.5 text-[13px]">
            {item.reasons.slice(0, MAX_CHECKS).map((r, i) => (
              <CheckLine key={`${String(i)}-${r.text}`} state={checkState(r.ok)}>
                {r.text}
              </CheckLine>
            ))}
          </div>
        )}
      </div>

      <div className="min-w-0 flex flex-col items-start gap-1.5">
        {item.tickers.length > 0 && (
          <ul className="flex flex-wrap gap-1" aria-label={t("news.tickersAria")}>
            {item.tickers.slice(0, MAX_TICKERS).map((tk) => (
              <li key={tk}>
                <Link
                  to={`/research/${encodeURIComponent(tk)}`}
                  aria-label={t("news.researchFor", { ticker: tk })}
                  className="h-7 px-2.5 rounded-full bg-cream border border-line text-[12.5px] font-extrabold inline-flex items-center"
                >
                  {tk}
                </Link>
              </li>
            ))}
            {extra > 0 && (
              <li className="h-7 px-2 text-[12.5px] font-bold text-muted inline-flex items-center">
                {t("news.moreTickers", { n: extra })}
              </li>
            )}
          </ul>
        )}
        <UsedTag item={item} />
        {shock && (
          <Link to={shock} className="text-[12.5px] font-bold text-dost-deep underline">
            {t("news.seeCheck")}
          </Link>
        )}
      </div>
    </article>
  );
}
