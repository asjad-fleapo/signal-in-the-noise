import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { MarketStrip } from "@/types";
import { istWeekday } from "./homeModel";

/**
 * Eyebrow (page name, date, market state), the greeting and the coral "Something happened? Check it" button.
 * The eyebrow sits inside the h1 so the page is named "Today's 40 chances" for screen readers.
 */
export default function HomeHeader({ market }: { market: MarketStrip | null }) {
  const { t, lang } = useLang();
  const parts = [t("page.home")];
  if (market) {
    parts.push(`${istWeekday(market.as_of, lang)} ${dateLong(market.as_of, lang)}`);
    parts.push(market.market_open ? t("home.eyebrowOpen", { min: market.delayed_minutes }) : t("home.eyebrowClosed"));
  }
  return (
    <div className="flex items-end justify-between gap-4 h-[58px]">
      <h1 className="text-[26px] font-extrabold tracking-tight leading-tight min-w-0">
        <span className="eyebrow block">{parts.join(" · ")}</span>
        <span className="block truncate">{t("home.greeting")}</span>
      </h1>
      <Link
        to="/shock"
        className="btn-go h-12 px-5 flex items-center gap-2.5 text-[15.5px] whitespace-nowrap flex-none"
      >
        <Icon id="t-shock" className="w-5 h-5" />
        {t("home.checkIt")}
      </Link>
    </div>
  );
}
