import { useLang } from "@/i18n";
import { Icon } from "@/components/ui/Sprite";

/** Always visible, never dismissible (spec 00, Guardrails). */
export default function GuardrailFooter() {
  const { t } = useLang();
  return (
    <footer className="foot">
      <Icon id="i-cap" />
      <span>
        <b>{t("guard.footerLead")}</b> {t("guard.footer")}
      </span>
    </footer>
  );
}
