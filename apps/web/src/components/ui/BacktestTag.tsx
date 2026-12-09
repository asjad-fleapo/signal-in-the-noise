import { useLang } from "@/i18n";
import { TAGS, kit } from "@/i18n/labels";

interface Props {
  /** Replaces the tag text; keep it in Latin capitals. */
  label?: string;
}

/** Mandatory next to any calibration, Sharpe, CAGR or drawdown figure that is not live (spec 00 §8). */
export default function BacktestTag({ label = TAGS.backtest }: Props) {
  const { lang } = useLang();
  return (
    <span className="bt">
      {label}
      <span className="sr-only">: {kit("backtestAria", lang)}</span>
    </span>
  );
}

/** Marks practice money and paper trades: nothing here is a real order. */
export function PaperTag({ label = TAGS.paper }: Props) {
  const { lang } = useLang();
  return (
    <span className="lv">
      {label}
      <span className="sr-only">: {kit("paperAria", lang)}</span>
    </span>
  );
}

/** Marks a figure measured live (never a track record before it exists). */
export function LiveTag({ label = TAGS.live }: Props) {
  const { lang } = useLang();
  return (
    <span className="lv">
      {label}
      <span className="sr-only">: {kit("liveAria", lang)}</span>
    </span>
  );
}
