import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

/** The panel's paper-money guardrail line (`.gr`): "Practice money only." plus the panel's own sentence. */
export default function GuardNote({ text, className = "" }: { text: string; className?: string }) {
  const { t } = useLang();
  return (
    <p className={`gr ${className}`.trim()}>
      <Icon id="i-cap" />
      <span>
        <b>{t("portfolio.guardLead")}</b> {text}
      </span>
    </p>
  );
}
