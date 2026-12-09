import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { type Highlight, joinList, ticks } from "./doc";

interface Props {
  /** `source.pages`; null for a web page (no ticks). */
  pages: number | null;
  /** Pages holding a highlight, ascending. */
  citedPages: number[];
  /** Highlights, to label each cited tick with its receipt. */
  list: Highlight[];
  current: number | null;
  highlightIndex: number;
  onPage: (page: number) => void;
  onPrevHighlight: () => void;
  onNextHighlight: () => void;
}

const PLAIN_TICK =
  "w-[14px] h-[22px] rounded-[4px] bg-mist text-[9.5px] font-bold text-muted grid place-items-center num";
const CITED_TICK =
  "relative w-[26px] h-[28px] rounded-[5px] text-[12px] font-extrabold grid place-items-center num flex-none";
const STEP = "w-9 h-9 rounded-xl grid place-items-center disabled:opacity-50 disabled:cursor-default";

/** "Page 4 of 18", the strip of page ticks (cited pages are bigger buttons with a dot) and the highlight stepper. */
export default function PageNavigator({
  pages,
  citedPages,
  list,
  current,
  highlightIndex,
  onPage,
  onPrevHighlight,
  onNextHighlight,
}: Props) {
  const { t } = useLang();
  const total = list.length;
  const labelsOn = (p: number) =>
    joinList([...new Set(list.filter((h) => h.page === p).map((h) => h.label))], t("sources.and"));
  const strip = ticks(pages, citedPages);
  const groupLabel =
    citedPages.length > 0
      ? t("sources.pagesAria", { list: joinList(citedPages, t("sources.and")) })
      : t("sources.pagesAriaNone");

  return (
    <div className="h-[52px] flex-none px-4 flex items-center gap-3 border-b border-line">
      <p className="text-[14px] font-extrabold num whitespace-nowrap">
        {pages === null || current === null ? t("sources.webPage") : t("sources.pageOf", { n: current, m: pages })}
      </p>
      {strip.length > 0 && (
        <div className="flex items-end gap-1 ml-1 min-w-0 overflow-hidden" role="group" aria-label={groupLabel}>
          {strip.map((tick, i) => {
            if (tick === "gap") {
              return (
                <span key={`gap${String(i)}`} className="text-muted text-[12px] font-bold" aria-hidden="true">
                  …
                </span>
              );
            }
            if (!citedPages.includes(tick)) {
              return (
                <span key={tick} className={PLAIN_TICK} title={t("sources.tickNotStored")} aria-hidden="true">
                  {tick}
                </span>
              );
            }
            const isCurrent = tick === current;
            return (
              <button
                key={tick}
                type="button"
                className={`${CITED_TICK} ${isCurrent ? "bg-dost text-white" : "bg-white text-dost-deep shadow-[inset_0_0_0_2px_var(--color-dost)]"}`}
                aria-label={t("sources.tickAria", { n: tick, label: labelsOn(tick) })}
                aria-current={isCurrent ? "page" : undefined}
                onClick={() => {
                  onPage(tick);
                }}
              >
                {tick}
                <span
                  className="absolute -top-[5px] -right-[5px] w-[11px] h-[11px] rounded-full bg-hl border-2 border-white"
                  aria-hidden="true"
                />
              </button>
            );
          })}
        </div>
      )}
      {total > 0 && (
        <div className="ml-auto flex items-center gap-1.5 flex-none">
          <button
            type="button"
            className={`${STEP} bg-dost-soft text-dost-deep`}
            disabled={highlightIndex <= 0}
            aria-label={t("sources.prevHighlight")}
            onClick={onPrevHighlight}
          >
            <Icon id="i-chev" className="w-4 h-4 rotate-180" />
          </button>
          <span className="text-[13px] font-bold num whitespace-nowrap" aria-live="polite">
            {t("sources.highlightOf", { i: highlightIndex + 1, n: total })}
          </span>
          <button
            type="button"
            className={`${STEP} bg-dost-soft text-dost-deep`}
            disabled={highlightIndex >= total - 1}
            aria-label={t("sources.nextHighlight")}
            onClick={onNextHighlight}
          >
            <Icon id="i-chev" className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
}
