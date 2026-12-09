import type { KeyboardEvent } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { pct } from "@/lib/format";
import type { StressResult } from "@/types";
import Pill from "./Pill";
import { plainLabel, stateWords, techLabel } from "./stressLabels";
import { cardState } from "./stressModel";

interface Props {
  result: StressResult;
  selected: boolean;
  stop: number;
  onSelect: () => void;
  /** Arrow keys move focus between the cards (spec 16 §9). */
  onKeyDown: (e: KeyboardEvent<HTMLButtonElement>) => void;
}

/** One what-if test (spec 16 §3.2): plain label, technical label, the signed whole-book move and a word state. */
export default function StressCard({ result, selected, stop, onSelect, onKeyDown }: Props) {
  const { t } = useLang();
  const state = cardState(result);
  const ring = selected ? "!border-2 !border-dost shadow-[0_0_0_4px_#EEF0FF]" : "";
  return (
    <button
      type="button"
      className={`card text-left px-4 py-2.5 flex flex-col min-w-0 ${ring}`}
      aria-pressed={selected}
      onClick={onSelect}
      onKeyDown={onKeyDown}
      data-key={result.key}
    >
      <span className="text-[15px] font-extrabold leading-tight truncate">{plainLabel(result, t)}</span>
      <span className="text-[12.5px] font-semibold text-muted truncate">{techLabel(result, t)}</span>
      <span className="mt-auto flex items-end justify-between gap-2">
        <b className="text-[34px] leading-[38px] font-extrabold num">{pct(result.portfolio_pct)}</b>
        {selected ? (
          <span className="pb-1.5 text-[11.5px] font-extrabold text-dost-deep flex items-center gap-0.5 whitespace-nowrap">
            {t("portfolio.showingBelow")}
            <Icon id="i-down" className="w-3.5 h-3.5" />
          </span>
        ) : null}
      </span>
      <Pill tone={state === "breach" ? "over" : "ok"} className="self-start mt-0.5">
        {stateWords(state, pct(stop, 0), t)}
      </Pill>
    </button>
  );
}
