import { useLang } from "@/i18n";
import { Icon } from "./Sprite";

interface Props {
  /** "short" sits inside forecast and portfolio cards; "full" repeats the footer disclosure. */
  variant?: "short" | "full";
  className?: string;
}

/** Splits "Lead sentence. Rest." so the lead can be bold, as in the frame. */
function splitLead(text: string): [string, string] {
  const end = text.search(/[.।]\s/);
  return end < 0 ? [text, ""] : [text.slice(0, end + 1), text.slice(end + 2)];
}

/** The "we teach, we don't tip" line required next to every forecast and portfolio number (spec 00 §8). */
export default function GuardrailLine({ variant = "short", className = "" }: Props) {
  const { t } = useLang();
  const [lead, rest] = variant === "full" ? [t("guard.footerLead"), t("guard.footer")] : splitLead(t("guard.short"));
  return (
    <p className={`gr ${className}`.trim()}>
      <Icon id="i-cap" />
      <span>
        <b>{lead}</b> {rest}
      </span>
    </p>
  );
}
