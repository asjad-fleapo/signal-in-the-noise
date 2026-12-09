import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { num, pct } from "@/lib/format";
import type { Research } from "@/types";
import { initials } from "./logic";

interface Props {
  research: Pick<Research, "name" | "ticker" | "sector" | "price" | "change_pct">;
  /** Position in today's ranking, from the cached forecasts list; null hides "#1 of 40 today". */
  rank: number | null;
}

/** Back link, initials tile, name, ticker line and the day's price (spec 03 §3). */
export default function StockHeader({ research, rank }: Props) {
  const { t } = useLang();
  const up = research.change_pct >= 0;
  const line = t("research.tickerLine", { ticker: research.ticker, sector: research.sector });
  return (
    <div className="flex items-center gap-3 min-w-0">
      <Link
        to="/"
        className="size-11 rounded-full bg-white border border-line grid place-items-center flex-none"
        aria-label={t("research.back")}
      >
        <Icon id="i-back" className="w-5 h-5" />
      </Link>
      <span
        className="size-12 rounded-2xl bg-[#1E3A8A] text-white font-extrabold grid place-items-center text-[15px] flex-none"
        aria-hidden="true"
      >
        {initials(research.name)}
      </span>
      <div className="min-w-0">
        <h1 className="text-[26px] font-extrabold tracking-tight leading-tight truncate">{research.name}</h1>
        <p className="text-[12.5px] text-muted font-semibold">
          {line}
          {rank !== null && <> · {t("research.rank", { rank })}</>}
        </p>
      </div>
      <div className="pl-4 border-l border-line">
        <p className="num font-extrabold text-[20px] leading-tight">₹{num(research.price)}</p>
        <p className={`num text-[12.5px] font-bold ${up ? "up" : "down"}`}>
          <span aria-hidden="true">{up ? "▲" : "▼"} </span>
          {t("research.today", { change: pct(research.change_pct) })}
        </p>
      </div>
    </div>
  );
}

/** The header before the research has loaded (or when it cannot): the page name and the ticker asked for. */
export function PageTitle({ ticker }: { ticker: string }) {
  const { t } = useLang();
  return (
    <div className="min-w-0">
      <h1 className="text-[26px] font-extrabold tracking-tight leading-tight">{t("page.research")}</h1>
      <p className="text-[12.5px] text-muted font-semibold truncate">{ticker}</p>
    </div>
  );
}
