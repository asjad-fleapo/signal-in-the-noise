import { Icon } from "@/components/ui/Sprite";
import { type StringKey, useLang } from "@/i18n";
import type { FeedItem } from "@/types";

interface Props {
  reasons: FeedItem["reasons"];
  burst: FeedItem["burst"];
}

/** The fixed second sentence for each rung of the ladder, by position: filing, outlets, burst (spec 13 Logic). */
const EXPAND: readonly StringKey[] = ["shockResult.reasonFiling", "shockResult.reasonOutlets"];
const LADDER_BURST = 2;

/**
 * Why nothing changed, in plain words: each failed check with a ✗ disc (or "!" when unsure), the server's
 * short lead, and a fixed sentence from i18n so no model writes this copy.
 */
export default function ReasonList({ reasons, burst }: Props) {
  const { t } = useLang();
  if (reasons.length === 0) return null;
  const expand = (i: number): string | null => {
    if (i < EXPAND.length) return t(EXPAND[i]);
    if (i !== LADDER_BURST) return null;
    return burst
      ? t("shockResult.reasonBurst", { n: burst.accounts, m: burst.window_minutes })
      : t("shockResult.reasonBurstNoData");
  };
  return (
    <section aria-labelledby="shock-reasons">
      <h3 id="shock-reasons" className="text-[15px] font-extrabold">
        {reasons.length === 3 ? t("shockResult.reasonsThree") : t("shockResult.reasonsTitle")}
      </h3>
      <ol className="mt-1.5 flex flex-col gap-1.5">
        {reasons.map((r, i) => {
          const failed = r.ok === false;
          const more = failed ? expand(i) : null;
          return (
            <li key={`${String(i)}-${r.text}`} className="flex items-start gap-2.5 text-[14px] leading-snug">
              <span
                className={`mt-0.5 w-5 h-5 rounded-full grid place-items-center flex-none text-white ${
                  r.ok === true ? "bg-bull" : failed ? "bg-bear" : "bg-skep"
                }`}
              >
                <Icon id={r.ok === true ? "i-check" : failed ? "i-x" : "i-warn"} className="w-3 h-3" />
                {r.ok !== true && (
                  <span className="sr-only">
                    {failed ? t("shockResult.reasonFailed") : t("shockResult.reasonUnsure")}:{" "}
                  </span>
                )}
              </span>
              <span>
                <b lang="en">{r.text.replace(/[.।]\s*$/, "")}.</b> {more}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
