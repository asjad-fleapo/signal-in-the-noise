import type { Ref } from "react";
import { useLang } from "@/i18n";
import type { ShockResult } from "@/types";
import ChanceGuard from "./ChanceGuard";
import HeroTitle from "./HeroTitle";
import HiddenTextReveal from "./HiddenTextReveal";
import QuarantineNote from "./QuarantineNote";
import ScannerExplainer from "./ScannerExplainer";
import UnchangedChance from "./UnchangedChance";
import { claimedPct } from "./resultModel";

interface Props {
  result: ShockResult;
  headingRef: Ref<HTMLHeadingElement>;
  nameOf: (ticker: string) => string;
}

/** Frame 14, column 3: the hidden line shown as quoted evidence, the unchanged chance, the quarantine, the scanner. */
export default function ResultInjection({ result, headingRef, nameOf }: Props) {
  const { t } = useLang();
  const { item } = result;
  const inj = item.injection ?? null;
  const first = result.unchanged.at(0);
  const isFile = item.file_name !== null;
  return (
    <div className="flex flex-col gap-3 h-full min-h-0">
      <HeroTitle
        title={isFile ? t("shockResult.heroTrick") : t("shockResult.heroTrickText")}
        trust={item.trust}
        headingRef={headingRef}
        size={27}
      />
      {inj && (
        <HiddenTextReveal
          fileName={item.file_name}
          page={inj.page}
          pages={item.file?.pages ?? null}
          visibleText={inj.visible_text ?? null}
          hiddenText={inj.hidden_text}
          technique={inj.technique}
        />
      )}
      <div className="grid grid-cols-2 gap-3">
        <UnchangedChance
          stock={first ? { name: nameOf(first.ticker), p: first.p_yes } : null}
          pill={t("shockResult.noChangePill")}
          size={46}
        />
        <QuarantineNote
          stock={first ? { ticker: first.ticker, p: first.p_yes } : null}
          claimed={inj ? claimedPct(inj.hidden_text) : null}
          isFile={isFile}
        />
      </div>
      <ScannerExplainer />
      <ChanceGuard p={first?.p_yes ?? null} />
    </div>
  );
}
