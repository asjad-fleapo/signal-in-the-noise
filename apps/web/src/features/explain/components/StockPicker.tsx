import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

export interface PickerOption {
  ticker: string;
  name: string;
  /** Null when the forecast list has not loaded. */
  p_yes: number | null;
}

interface Props {
  current: string;
  /** The pills, current stock first (spec 17 Logic 2). */
  options: PickerOption[];
  /** Every stock, for the "All 40" list. */
  all: PickerOption[];
  onPick: (ticker: string) => void;
}

const PILL =
  "inline-flex items-center gap-2 h-[38px] px-3.5 rounded-full border text-[14px] font-bold whitespace-nowrap";

/** Pills for the current and the top stocks, plus an "All 40" list (a native select: keyboard and screen-reader ready). */
export default function StockPicker({ current, options, all, onPick }: Props) {
  const { t } = useLang();
  return (
    <div className="flex items-center gap-2 flex-none" role="group" aria-label={t("explain.pickerLabel")}>
      {options.map((o) => {
        const on = o.ticker === current;
        return (
          <button
            key={o.ticker}
            type="button"
            aria-pressed={on}
            className={`${PILL} ${on ? "bg-ink border-ink text-white" : "bg-white border-line"}`}
            onClick={() => {
              if (!on) onPick(o.ticker);
            }}
          >
            {o.name}
            {o.p_yes === null ? null : (
              <>
                {" "}
                <b className={`font-extrabold num ${on ? "text-hl" : "text-dost"}`}>{o.p_yes}</b>
              </>
            )}
          </button>
        );
      })}
      {all.length > options.length ? (
        <span
          className={`${PILL} relative bg-white border-line text-dost has-[select:focus-visible]:outline-2 has-[select:focus-visible]:outline-dost has-[select:focus-visible]:outline-offset-2`}
        >
          <Icon id="i-search" className="w-4 h-4" />
          {t("explain.pickerAll", { n: all.length })}
          <select
            className="absolute inset-0 opacity-0 cursor-pointer"
            aria-label={t("explain.pickerAllAria", { n: all.length })}
            value=""
            onChange={(e) => {
              onPick(e.target.value);
            }}
          >
            <option value="" disabled>
              {t("explain.pickerAll", { n: all.length })}
            </option>
            {all.map((o) => (
              <option key={o.ticker} value={o.ticker}>
                {o.name}
              </option>
            ))}
          </select>
        </span>
      ) : null}
    </div>
  );
}
