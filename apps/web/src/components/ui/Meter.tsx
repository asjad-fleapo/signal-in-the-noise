import { useLang } from "@/i18n";
import { METER_STATES, kit } from "@/i18n/labels";
import { pct } from "@/lib/format";
import type { Limit } from "@/types";
import { Icon } from "./Sprite";

interface Props {
  label: string;
  /** Current value (drawdown as a negative %). */
  current: number;
  /** The limit (drawdown stop as a negative %). */
  limit: number;
  /** From the API (`Limit.state`), never computed here. */
  state: Limit["state"];
  /** Muted text after the label, e.g. the ticker. */
  detail?: string;
  format?: (n: number) => string;
}

/** The track shows 0–120% of the limit, so the limit mark sits at 83.3% (spec 15 Logic 2). */
function fillPct(current: number, limit: number): number {
  if (limit === 0) return 0;
  return Math.min(Math.abs(current) / (Math.abs(limit) * 1.2), 1) * 100;
}

const asPct = (n: number) => pct(n, Number.isInteger(n) ? 0 : 1, false);

/** A risk limit: current vs limit on a track, plus an icon and a word for the state. */
export default function Meter({ label, current, limit, state, detail, format = asPct }: Props) {
  const { lang } = useLang();
  const s = METER_STATES[state];
  const width = fillPct(current, limit);
  return (
    <div className="text-[13px] font-semibold">
      <p className="flex justify-between gap-3">
        <span>
          {label} {detail && <span className="text-muted">{detail}</span>}
        </span>
        <span className="num">
          {format(current)} <span className="text-muted">{kit("of", lang, { limit: format(limit) })}</span>
        </span>
      </p>
      <div className="meter mt-2" aria-hidden="true">
        <span className={`${s.fill} min-w-1`} style={{ width: `${width}%` }} />
        <i className="lim left-[83.3%]!" />
      </div>
      <p className={`mt-1.5 text-[12px] flex items-center gap-1 ${s.text}`}>
        <Icon id={s.icon} className="w-3.5 h-3.5" />
        {s.label[lang]}
      </p>
    </div>
  );
}
