import { Link } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import type { FeedResponse, Forecast } from "@/types";
import CardError from "./CardError";
import { caughtToday, fakeHeading, fakeReason, staysFor } from "./homeModel";

interface Props {
  feed: FeedResponse | null;
  /** Load failed with nothing cached. */
  failed: boolean;
  forecasts: readonly Forecast[];
  onRetry: () => void;
}

const SEE_HOW = "/news?trust=rejected,injection";

/**
 * "We caught 2 fakes today": the newest rejected and trick items, each with its badge, the reason, and the
 * number it did not move. With nothing caught today the card turns neutral. Feed text is rendered as text.
 */
export default function FakesCaughtCard({ feed, failed, forecasts, onRetry }: Props) {
  const { t } = useLang();
  const caught = feed?.caught_today ?? 0;
  const title = caught === 1 ? t("home.fakesTitleOne") : t("home.fakesTitle", { n: caught });
  const checked = feed ? Object.values(feed.counts).reduce((a, b) => a + b, 0) : 0;
  const coral = caught > 0;
  return (
    <section
      className={coral ? "rounded-[20px] bg-coral-soft border border-[#FFD8C8] px-4 py-3" : "card px-4 py-3"}
      aria-label={feed ? (coral ? title : t("home.fakesNone")) : t("nav.news")}
    >
      <div className="flex items-center gap-2.5">
        <span
          className={`w-9 h-9 rounded-full grid place-items-center text-white flex-none ${coral ? "bg-coral" : "bg-wait-deep"}`}
          aria-hidden="true"
        >
          <Icon id="i-eyeoff" className="w-[18px] h-[18px]" />
        </span>
        <h2 className="text-[19px] font-extrabold flex-1 leading-tight">
          {feed ? (coral ? title : t("home.fakesNone")) : t("nav.news")}
        </h2>
        <Link to={SEE_HOW} className="text-[13px] font-bold text-coral-deep flex items-center gap-1 whitespace-nowrap">
          {t("home.seeHow")}
          <Icon id="i-chev" className="w-4 h-4" />
        </Link>
      </div>
      {feed ? (
        coral ? (
          <ul className="mt-2.5 space-y-2">
            {caughtToday(feed.items).map((item) => {
              const stays = staysFor(item, forecasts);
              return (
                <li key={item.id}>
                  <Link
                    to={`/news#${encodeURIComponent(item.id)}`}
                    className="block bg-white rounded-2xl px-3 py-2.5 hover:shadow-card"
                  >
                    <span className="flex items-center justify-between gap-2">
                      <TrustBadge trust={item.trust} />
                      {stays ? (
                        <span className="text-[12px] font-bold text-muted num">
                          {t("home.stays", { name: stays.ticker, p: stays.p })}
                        </span>
                      ) : null}
                    </span>
                    <span className="block mt-1 text-[14.5px] font-bold leading-snug truncate">
                      {fakeHeading(item)}
                    </span>
                    <span className="block text-[12.5px] leading-snug text-muted font-medium mt-0.5 truncate">
                      {fakeReason(item)}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="mt-2 text-[13.5px] text-muted font-medium">{t("home.fakesChecked", { n: checked })}</p>
        )
      ) : (
        <div className="mt-3">
          {failed ? <CardError message={t("home.fakesError")} onRetry={onRetry} /> : <Skeleton w="100%" h={150} />}
        </div>
      )}
    </section>
  );
}
