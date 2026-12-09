import { useLang } from "@/i18n";
import { slicePassage } from "./logic";

interface Props {
  text: string;
  quote: string;
  quoteStart: number;
  quoteEnd: number;
}

/**
 * The cited passage with the exact quote in `<mark>` and the lines around it muted (spec 05 Logic 4).
 * Every part is a text node: document text is untrusted data and is never parsed as HTML.
 */
export default function PassageQuote({ text, quote, quoteStart, quoteEnd }: Props) {
  const { t } = useLang();
  const parts = slicePassage(text, quote, quoteStart, quoteEnd);
  return (
    <>
      <p className="text-[15px] leading-[1.7]" lang="en">
        {parts.before && <span className="text-muted">{parts.before}</span>}
        <mark className="hl">{parts.quote}</mark>
        {parts.after && <span className="text-muted">{parts.after}</span>}
      </p>
      {parts.alone && <p className="mt-1 text-[12px] text-muted">{t("research.withoutContext")}</p>}
    </>
  );
}
