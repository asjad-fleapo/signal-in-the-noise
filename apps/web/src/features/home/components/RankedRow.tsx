import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { num, pct } from "@/lib/format";
import ChanceBar from "./ChanceBar";
import { direction, type RankedRow as Row } from "./homeModel";

const CHANGE = {
  up: { cls: "text-bull-deep", glyph: "▲ " },
  down: { cls: "text-bear-deep", glyph: "▼ " },
  flat: { cls: "text-muted", glyph: "" },
} as const;

/**
 * One ranked stock as a table row. The whole row is one link (stretched over the row) whose name reads
 * "HDFC Bank, rank 1, chance 62 out of 100, range 55 to 68"; "See why" is part of that link's area.
 */
export default function RankedRow({ row }: { row: Row }) {
  const { t } = useLang();
  const { rank, forecast: f, ready } = row;
  const [lo, hi] = f.band;
  const move = CHANGE[direction(f.change_pct)];
  const name = ready
    ? t("home.rowName", { name: f.name, rank, p: f.p_yes, lo, hi })
    : t("home.rowNameNotReady", { name: f.name, rank });
  const was = f.prev && f.reason && f.prev.p_yes !== f.p_yes ? f.prev.p_yes : undefined;
  return (
    <tr className="relative h-11 border-b border-[#F4EEE4] last:border-b-0 hover:bg-cream focus-within:bg-cream">
      <td className="pl-1 text-[14px] font-extrabold text-muted num">{rank}</td>
      <td className="min-w-0">
        <Link
          to={`/research/${encodeURIComponent(f.ticker)}?tab=team`}
          aria-label={name}
          className="block truncate focus-visible:outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:outline-2 focus-visible:after:outline-dost focus-visible:after:outline-offset-[-2px]"
        >
          <b className="block text-[15px] font-extrabold leading-tight truncate">{f.name}</b>
          <small className="block text-[11.5px] font-semibold text-muted leading-snug truncate">
            {f.ticker} · {f.sector}
          </small>
        </Link>
      </td>
      <td className="text-right num">
        <b className="block text-[14.5px] font-bold leading-tight">₹{num(f.price)}</b>
        <small className={`block text-[12px] font-bold leading-snug ${move.cls}`}>
          {move.glyph}
          {pct(Math.abs(f.change_pct), 1, false)}
        </small>
      </td>
      <td className="pl-3">
        {ready ? (
          <ChanceBar p={f.p_yes} was={was} />
        ) : (
          <span className="text-[13px] font-bold text-muted">{t("home.notReady")}</span>
        )}
      </td>
      <td className="text-[13.5px] font-bold num whitespace-nowrap">{ready ? t("home.range", { lo, hi }) : "–"}</td>
      <td aria-hidden="true" className="pr-1">
        <span className="flex items-center justify-end gap-0.5 text-[13px] font-bold text-dost whitespace-nowrap">
          {t("home.seeWhy")}
          <Icon id="i-chev" className="w-4 h-4" />
        </span>
      </td>
    </tr>
  );
}
