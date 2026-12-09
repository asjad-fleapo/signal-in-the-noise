import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

interface Props {
  items: { term: string; meaning: string }[];
}

/** The card shows at most this many terms (spec 17 §3). */
export const MAX_TERMS = 4;

/** "Words you might hear": each hard word with its plain meaning, as a definition list. */
export default function GlossaryChips({ items }: Props) {
  const { t } = useLang();
  if (items.length === 0) return null;
  return (
    <section className="card px-[18px] py-4 flex-1 min-h-0 flex flex-col" aria-labelledby="explain-glossary-title">
      <h2 id="explain-glossary-title" className="text-[15px] font-extrabold leading-[22px] flex items-center gap-2">
        <Icon id="i-cap" className="w-4 h-4 text-dost" />
        {t("explain.glossaryTitle")}
      </h2>
      <dl className="mt-2 flex flex-col justify-between gap-3 flex-1">
        {items.slice(0, MAX_TERMS).map((g) => (
          <div key={g.term}>
            <dt className="inline-flex items-center h-7 px-2.5 rounded-[9px] bg-dost-soft text-dost-deep text-[14.5px] font-extrabold">
              {g.term}
            </dt>
            <dd className="text-[15px] leading-[22px] font-medium mt-1">{g.meaning}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
