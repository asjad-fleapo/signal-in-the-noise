import DotGrid from "@/components/ui/DotGrid";
import { useLang } from "@/i18n";
import { UNIVERSE } from "./resultModel";

interface Props {
  /** The stock the item named and its chance, unchanged; null when it named none. */
  stock: { name: string; p: number } | null;
  /** "= unchanged" (fake) or "= no change" (trick). */
  pill: string;
  /** Size of the big number in px (54 on the fake frame, 46 on the trick frame). */
  size?: number;
}

/** The proof that nothing moved: the same chance as before the item, with as many dots filled. */
export default function UnchangedChance({ stock, pill, size = 54 }: Props) {
  const { t } = useLang();
  if (!stock) {
    return (
      <div className="card !rounded-[20px] p-3.5 text-[14px] font-bold flex items-center">
        {t("shockResult.noneTouched", { n: UNIVERSE })}
      </div>
    );
  }
  return (
    <div className="card !rounded-[20px] p-3.5 flex items-center gap-4">
      <DotGrid p={stock.p} size={7} gap={2} />
      <div className="min-w-0">
        <p className="text-[14px] font-extrabold leading-snug">{t("shockResult.stays", { name: stock.name })}</p>
        <p className="flex flex-wrap items-baseline gap-x-1.5">
          <span className="font-extrabold num leading-none" style={{ fontSize: size }}>
            {stock.p}
          </span>
          <span className="text-[13px] font-semibold text-muted">{t("shockResult.outOf100")}</span>
        </p>
        <span className="mt-1.5 inline-block rounded-full bg-wait-soft text-wait-deep px-2.5 py-0.5 text-[12.5px] font-extrabold">
          {pill}
        </span>
      </div>
    </div>
  );
}
