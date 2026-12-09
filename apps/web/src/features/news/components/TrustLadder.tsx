import { useLang, type StringKey } from "@/i18n";

const STEPS: { name: StringKey; question: StringKey }[] = [
  { name: "news.ladder1", question: "news.ladder1Q" },
  { name: "news.ladder2", question: "news.ladder2Q" },
  { name: "news.ladder3", question: "news.ladder3Q" },
  { name: "news.ladder4", question: "news.ladder4Q" },
];

/** "How we check": the four ladder steps in the server's fixed order (spec 08 §3.4). */
export default function TrustLadder() {
  const { t } = useLang();
  return (
    <section aria-labelledby="news-ladder" className="card !rounded-[22px] px-4 py-3 flex items-center gap-4 flex-none">
      <h2 id="news-ladder" className="text-[15px] font-extrabold whitespace-nowrap">
        {t("news.ladderTitle")}
      </h2>
      <ol className="flex-1 grid grid-cols-4 gap-3">
        {STEPS.map((s, i) => (
          <li key={s.name} className="rounded-2xl bg-cream border border-line px-3 py-2 flex items-center gap-2.5">
            <span
              className="w-7 h-7 rounded-full bg-dost-soft text-dost-deep grid place-items-center text-[13px] font-extrabold flex-none"
              aria-hidden="true"
            >
              {i + 1}
            </span>
            <span className="min-w-0">
              <span className="block text-[13.5px] font-extrabold">{t(s.name)}</span>
              <span className="block text-[12.5px] font-semibold text-muted">{t(s.question)}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
