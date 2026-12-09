import type { Ref } from "react";
import AgentAvatar from "@/components/ui/AgentAvatar";
import GuardrailLine from "@/components/ui/GuardrailLine";
import { useApi } from "@/hooks/useApi";
import { useLang } from "@/i18n";
import type { Research, ShockResult } from "@/types";
import ChanceDiff from "./ChanceDiff";
import HeroTitle from "./HeroTitle";
import LedgerSavedLink from "./LedgerSavedLink";
import OtherMoves from "./OtherMoves";
import PortfolioDelta from "./PortfolioDelta";
import UnchangedChance from "./UnchangedChance";
import { heldTickers, rankDiffs } from "./resultModel";

interface Props {
  result: ShockResult;
  headingRef: Ref<HTMLHeadingElement>;
  nameOf: (ticker: string) => string;
  resolvesOn: string | null;
  animate: boolean;
  /** Open a receipt of `ticker` (new ones in place, older ones on its research page). */
  onReceipt: (label: string, ticker: string) => void;
}

/** Frame 12, column 3: what changed for the hero stock, why (with receipts), the others, the book, the ledger. */
export default function ResultReal({ result, headingRef, nameOf, resolvesOn, animate, onReceipt }: Props) {
  const { t } = useLang();
  const ranked = rankDiffs(result.diffs, heldTickers(result));
  const hero = ranked.at(0) ?? null;
  // Chip words for older receipts (S1…) come from the stock's research doc; until it lands the chip shows "S1".
  const research = useApi<Research>(hero ? `/api/research/${encodeURIComponent(hero.ticker)}` : null);
  const receipts = [...result.new_receipts, ...(research.data?.receipts ?? [])];
  const first = result.unchanged.at(0);
  return (
    <div className="flex flex-col gap-3 h-full min-h-0">
      <HeroTitle
        title={hero ? t("shockResult.heroReal") : t("shockResult.heroRealNone")}
        trust={result.item.trust}
        headingRef={headingRef}
        size={30}
      />
      {hero ? (
        <ChanceDiff
          diff={hero}
          receipts={receipts}
          resolvesOn={resolvesOn}
          animate={animate}
          onReceipt={(label) => {
            onReceipt(label, hero.ticker);
          }}
        />
      ) : (
        <UnchangedChance
          stock={first ? { name: nameOf(first.ticker), p: first.p_yes } : null}
          pill={t("shockResult.noChangePill")}
        />
      )}
      {result.judge_text && (
        <p className="flex items-start gap-2.5">
          <AgentAvatar agent="judge" size={30} className="flex-none" />
          <span className="rounded-[16px] rounded-tl-sm bg-dost-soft px-3 py-1.5 text-[14px] font-semibold leading-snug">
            <span className="sr-only">{t("shockResult.judgeSays")}: </span>
            <span lang="en">{result.judge_text}</span>
          </span>
        </p>
      )}
      <div className="grid grid-cols-2 gap-3">
        <OtherMoves diffs={ranked.slice(1)} rethought={result.diffs.length} />
        <PortfolioDelta portfolio={result.portfolio} nameOf={nameOf} />
      </div>
      {hero && <LedgerSavedLink rows={result.ledger_rows_written} version={hero.version} />}
      <GuardrailLine className="mt-auto" />
    </div>
  );
}
