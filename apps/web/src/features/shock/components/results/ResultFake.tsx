import type { Ref } from "react";
import { useLang } from "@/i18n";
import type { ShockResult } from "@/types";
import BurstTimeline from "./BurstTimeline";
import ChanceGuard from "./ChanceGuard";
import HeroTitle from "./HeroTitle";
import PoliteReply from "./PoliteReply";
import ReasonList from "./ReasonList";
import UnchangedChance from "./UnchangedChance";

interface Props {
  result: ShockResult;
  headingRef: Ref<HTMLHeadingElement>;
  nameOf: (ticker: string) => string;
}

/**
 * Frame 13, column 3 (also `held` and a broken run): nothing changed, the unchanged chance as proof, the
 * posting burst, the reasons in plain words and a polite reply. It never repeats the claim itself.
 */
export default function ResultFake({ result, headingRef, nameOf }: Props) {
  const { t } = useLang();
  const { item } = result;
  const fake = result.outcome === "rejected" && result.status !== "failed";
  const title =
    result.status === "failed"
      ? t("shockResult.heroFailed")
      : fake
        ? t("shockResult.heroFake")
        : t("shockResult.heroHeld");
  const stocks = result.unchanged.map((u) => ({ name: nameOf(u.ticker), p: u.p_yes }));
  const [first = null, second = null] = stocks;
  // The second card is the burst when there is one, else a second unchanged stock (spec 13 §6).
  const shown = item.burst ? 1 : 2;
  const rest = stocks.slice(shown);
  return (
    <div className="flex flex-col gap-3 h-full min-h-0">
      <HeroTitle title={title} trust={item.trust} headingRef={headingRef} size={31} />
      <div className="grid grid-cols-2 gap-3">
        <UnchangedChance stock={first} pill={t("shockResult.unchangedPill")} />
        {item.burst ? (
          <BurstTimeline burst={item.burst} />
        ) : (
          second && <UnchangedChance stock={second} pill={t("shockResult.unchangedPill")} />
        )}
      </div>
      {rest.length > 0 && (
        <p className="text-[13.5px] font-semibold text-muted">
          {t("shockResult.alsoUnchanged", { list: rest.map((s) => `${s.name} ${String(s.p)}`).join(", ") })}
        </p>
      )}
      <ReasonList reasons={item.reasons} burst={item.burst} />
      {fake && result.polite_reply && <PoliteReply text={result.polite_reply} />}
      <ChanceGuard p={first?.p ?? null} />
    </div>
  );
}
