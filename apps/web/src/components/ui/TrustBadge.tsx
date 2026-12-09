import { useLang } from "@/i18n";
import { TRUST_LABELS } from "@/i18n/labels";
import type { Trust } from "@/types";
import { Icon } from "./Sprite";

interface Props {
  trust: Trust;
  /** Icon only; the words stay available to screen readers and as a tooltip. */
  short?: boolean;
}

/** A feed item's trust verdict: icon + words, never colour alone (spec 00, Logic 1). */
export default function TrustBadge({ trust, short = false }: Props) {
  const { lang } = useLang();
  const { icon, tone, label } = TRUST_LABELS[trust];
  const words = label[lang];
  return (
    <span className={`tb ${tone}`} title={short ? words : undefined}>
      <span className="ic">
        <Icon id={icon} />
      </span>
      {short ? <span className="sr-only">{words}</span> : words}
    </span>
  );
}
