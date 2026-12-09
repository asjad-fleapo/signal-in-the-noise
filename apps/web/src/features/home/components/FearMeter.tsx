import { useLang } from "@/i18n";
import { num } from "@/lib/format";
import { type FearLevel, fearKnobPct, fearLevel } from "./homeModel";

const WORD = { low: "home.fearLow", medium: "home.fearMedium", high: "home.fearHigh" } as const satisfies Record<
  FearLevel,
  string
>;

/** India VIX on a calm-to-jumpy bar, with the value and a word so the colour is never the only signal. */
export default function FearMeter({ vix }: { vix: number }) {
  const { t } = useLang();
  const word = t(WORD[fearLevel(vix)]);
  const value = num(vix);
  return (
    <div className="w-[226px] flex-none rounded-2xl bg-cream border border-line px-3.5 py-2.5">
      <p className="flex justify-between text-[13px]">
        <span className="font-bold">
          {t("home.fear")} <span className="text-muted font-semibold">{t("home.fearVix")}</span>
        </span>
        <span className="num font-extrabold">
          {value} · {word}
        </span>
      </p>
      <div
        className="mt-2 h-2 rounded-full relative bg-linear-to-r from-[#86EFAC] via-[#FDE68A] to-[#FCA5A5]"
        role="img"
        aria-label={t("home.fearAria", { value, word })}
      >
        <span
          className="absolute -top-1 w-4 h-4 -ml-2 rounded-full bg-white border-[3px] border-ink"
          style={{ left: `${String(fearKnobPct(vix))}%` }}
        />
      </div>
      <p className="mt-1.5 flex justify-between text-[11px] font-bold text-muted" aria-hidden="true">
        <span>{t("home.fearCalm")}</span>
        <span>{t("home.fearJumpy")}</span>
      </p>
    </div>
  );
}
