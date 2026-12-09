import { useLang } from "@/i18n";

const POINTS = ["shockResult.scan1", "shockResult.scan2", "shockResult.scan3"] as const;

/** "How the scanner works": three numbered points in one row. */
export default function ScannerExplainer() {
  const { t } = useLang();
  return (
    <section aria-labelledby="shock-scanner">
      <h3 id="shock-scanner" className="text-[14px] font-extrabold">
        {t("shockResult.scanTitle")}
      </h3>
      <ol className="mt-1.5 grid grid-cols-3 gap-2.5">
        {POINTS.map((key, i) => (
          <li
            key={key}
            className="flex items-start gap-2 rounded-2xl bg-mist p-2.5 text-[12.5px] font-semibold leading-snug"
          >
            <span
              className="w-5 h-5 rounded-full bg-dost text-white grid place-items-center text-[11px] font-extrabold flex-none"
              aria-hidden="true"
            >
              {i + 1}
            </span>
            {t(key)}
          </li>
        ))}
      </ol>
    </section>
  );
}
