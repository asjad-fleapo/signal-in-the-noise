import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { MarketStrip } from "@/types";
import FearMeter from "./FearMeter";
import { istClock, vixOf } from "./homeModel";

type Mood = MarketStrip["mood"]["key"];

/** Icon tile per mood (spec 02 §5.7): ▲ on green, a dot on grey, a warning on amber. */
const LOOK: Record<
  Mood,
  { tile: string; icon: string | null; label: "home.moodCalm" | "home.moodMixed" | "home.moodJumpy" }
> = {
  calm: { tile: "bg-bull-soft text-bull-deep", icon: "i-tri-up", label: "home.moodCalm" },
  mixed: { tile: "bg-mist text-wait-deep", icon: null, label: "home.moodMixed" },
  jumpy: { tile: "bg-skep-soft text-skep-deep", icon: "i-warn", label: "home.moodJumpy" },
};

interface Props {
  market: MarketStrip | null;
  /** The market strip failed and there is nothing to show. */
  failed: boolean;
  /** Prices are old (app state): adds the amber note. */
  stale: boolean;
}

/** "Market mood · Calm today", the server's one-sentence summary and the fear meter. */
export default function MoodCard({ market, failed, stale }: Props) {
  const { t, lang } = useLang();
  if (!market) {
    return (
      <section className="card h-[88px] px-5 flex items-center gap-4" aria-label={t("home.moodLabel")}>
        {failed ? (
          <p className="text-[13.5px] text-muted font-semibold">{t("home.moodError")}</p>
        ) : (
          <Skeleton w="100%" h={48} />
        )}
      </section>
    );
  }
  const look = LOOK[market.mood.key];
  const vix = vixOf(market);
  return (
    <section className="card min-h-[88px] px-5 py-1 flex items-center gap-4" aria-label={t("home.moodLabel")}>
      <span className={`w-12 h-12 rounded-full grid place-items-center flex-none ${look.tile}`} aria-hidden="true">
        {look.icon ? <Icon id={look.icon} className="w-5 h-5" /> : <span className="w-3 h-3 rounded-full bg-current" />}
      </span>
      <div className="flex-1 min-w-0">
        <p className="text-[11.5px] font-extrabold tracking-[.08em] uppercase text-muted">{t("home.moodLabel")}</p>
        <p className="text-[19px] font-extrabold leading-tight">{t(look.label)}</p>
        <p className="text-[13.5px] text-muted font-medium">{market.mood.text[lang]}</p>
        {stale ? (
          <p className="mt-1 text-[12.5px] font-bold text-skep-deep flex items-center gap-1" role="status">
            <Icon id="i-clock" className="w-3.5 h-3.5" />
            {t("home.staleNote", { time: istClock(market.as_of) })}
          </p>
        ) : null}
      </div>
      {vix !== null ? <FearMeter vix={vix} /> : null}
    </section>
  );
}
