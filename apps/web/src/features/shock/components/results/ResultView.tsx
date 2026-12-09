import { Link } from "react-router";
import { type StringKey, useLang } from "@/i18n";
import type { ShockResult } from "@/types";
import { costInr } from "../format";

const OUTCOME_WORDS: Record<ShockResult["outcome"], StringKey> = {
  changed: "shock.resultChanged",
  rejected: "shock.resultRejected",
  quarantined: "shock.resultQuarantined",
  held: "shock.resultHeld",
};

/**
 * Result of a finished shock (frames 12–14). Stub: the outcome in one line, the cost, and the way back.
 * The full layouts (diffs, the fake's evidence, the hidden-text reveal) are built by issue #24.
 */
export default function ResultView({ result }: { result: ShockResult }) {
  const { t } = useLang();
  return (
    <section className="card p-6 max-w-[640px]" data-outcome={result.outcome} aria-labelledby="shock-result">
      <h2 id="shock-result" className="text-[24px] font-extrabold">
        {t(OUTCOME_WORDS[result.outcome])}
      </h2>
      <p className="mt-2 text-[15px] font-semibold text-muted num">
        {t("shock.resultCost", {
          calls: result.cost.llm_calls,
          inr: costInr(result.cost.inr),
          s: Math.round(result.cost.seconds),
        })}
      </p>
      <Link to="/shock" className="btn-pri mt-4 h-11 px-4 inline-flex items-center">
        {t("shock.checkAnother")}
      </Link>
    </section>
  );
}
