import { useLang } from "@/i18n";
import { clampChance } from "@/lib/format";

interface Props {
  band: [number, number];
  p: number;
}

/** "Honest range 55 to 68 in 100" with a 0–100 bar: the band as a light segment, the chance as a tick. */
export default function BandTile({ band, p }: Props) {
  const { t } = useLang();
  const lo = clampChance(Math.min(band[0], band[1]));
  const hi = clampChance(Math.max(band[0], band[1]));
  const at = clampChance(p);
  return (
    <div className="rounded-2xl bg-cream border border-line p-3">
      <p className="text-[12.5px] font-bold text-muted">{t("research.rangeTitle")}</p>
      <p className="text-[20px] font-extrabold num leading-tight">
        {t("research.rangeValue", { lo, hi })}{" "}
        <span className="text-[12.5px] font-bold text-muted">{t("research.in100")}</span>
      </p>
      <div
        className="mt-1.5 h-2 rounded-full bg-dot relative"
        role="img"
        aria-label={t("research.rangeAria", { lo, hi, p: at })}
      >
        <span
          data-part="band"
          className="absolute top-0 bottom-0 rounded-full bg-dost/35"
          style={{ left: `${lo}%`, width: `${hi - lo}%` }}
        />
        <span data-part="tick" className="absolute -top-1 w-1 h-4 rounded bg-dost" style={{ left: `${at}%` }} />
      </div>
    </div>
  );
}
