import GuardrailLine from "@/components/ui/GuardrailLine";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { opposite } from "@/lib/format";

/**
 * The guardrail line under an unchanged chance, with the opposite chance stated (spec 13 §8). With no
 * chance on screen it falls back to the shared short line.
 */
export default function ChanceGuard({ p }: { p: number | null }) {
  const { t } = useLang();
  if (p === null) return <GuardrailLine className="mt-auto" />;
  return (
    <p className="gr mt-auto">
      <Icon id="i-cap" />
      <span>
        <b>{t("shockResult.guardLead")}</b> {t("shockResult.guardChance", { p, q: opposite(p) })}
      </span>
    </p>
  );
}
