import { useLang } from "@/i18n";
import type { FeedItem } from "@/types";

type Burst = NonNullable<FeedItem["burst"]>;

const W = 180;
const H = 48;
const GAP = 3;

/** "140 identical posts in 9 minutes": the count in words, then one bar per minute (an image with a label). */
export default function BurstTimeline({ burst }: { burst: Burst }) {
  const { t } = useLang();
  const bins = burst.per_minute;
  const max = Math.max(1, ...bins);
  const peak = bins.indexOf(Math.max(...bins)) + 1;
  const bw = bins.length > 0 ? (W - GAP * (bins.length - 1)) / bins.length : 0;
  return (
    <div className="card !rounded-[20px] p-3.5 flex flex-col">
      <p className="text-[22px] font-extrabold num leading-tight">
        {t("shockResult.burstHead", { n: burst.accounts })}
      </p>
      <p className="text-[13px] font-semibold text-muted">{t("shockResult.burstSub", { m: burst.window_minutes })}</p>
      {bins.length > 0 && (
        <>
          <svg
            className="mt-2 w-full h-12"
            viewBox={`0 0 ${String(W)} ${String(H)}`}
            preserveAspectRatio="none"
            role="img"
            aria-label={t("shockResult.burstAria", { n: burst.accounts, m: burst.window_minutes, peak })}
          >
            {bins.map((v, i) => {
              const h = Math.max(2, (v / max) * H);
              return <rect key={i} x={i * (bw + GAP)} y={H - h} width={bw} height={h} rx={2} className="fill-bear" />;
            })}
          </svg>
          <p className="mt-1 flex justify-between text-[12px] font-semibold text-muted" aria-hidden="true">
            <span>{t("shockResult.burstStart")}</span>
            <span>{t("shockResult.burstEnd", { m: burst.window_minutes })}</span>
          </p>
        </>
      )}
    </div>
  );
}
