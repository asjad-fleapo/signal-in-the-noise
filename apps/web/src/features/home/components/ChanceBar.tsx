import { useLang } from "@/i18n";
import { chance, clampChance } from "@/lib/format";

interface Props {
  /** `Forecast.p_yes`, 0–100. */
  p: number;
  /** The previous version's number, struck through, when the forecast was revised. */
  was?: number;
}

/**
 * Chance cell: the number and an 8 px bar filled to `p`%. One colour for every row, never green or red:
 * a rank is not a recommendation (spec 02 §5.5). The bar is `role="img"` named "62 out of 100".
 */
export default function ChanceBar({ p, was }: Props) {
  const { t, lang } = useLang();
  const value = clampChance(p);
  return (
    <span className="flex items-center gap-3">
      <b className="text-[24px] font-extrabold w-[34px] leading-none text-dost-deep num">{value}</b>
      {was !== undefined ? (
        <span className="old text-[12px] num">
          <span className="sr-only">{t("home.was", { p: was })}</span>
          <span aria-hidden="true">{was}</span>
        </span>
      ) : null}
      <span
        className="flex-1 h-2 rounded-full bg-[#EFEBF6] relative overflow-hidden"
        role="img"
        aria-label={chance(value, lang)}
      >
        <i className="absolute inset-y-0 left-0 rounded-full bg-dost" style={{ width: `${String(value)}%` }} />
      </span>
    </span>
  );
}
