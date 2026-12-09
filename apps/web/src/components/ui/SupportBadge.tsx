import { useLang } from "@/i18n";
import { SUPPORT_LABELS } from "@/i18n/labels";
import type { Support } from "@/types";

interface Props {
  support: Support;
}

/** How the verifier judged one claim against its receipt: glyph + words (spec 00, Logic 1). */
export default function SupportBadge({ support }: Props) {
  const { lang } = useLang();
  const { tone, glyph, label } = SUPPORT_LABELS[support];
  return (
    <span className={`cs ${tone}`}>
      <span aria-hidden="true">{glyph}</span>
      {label[lang]}
    </span>
  );
}
