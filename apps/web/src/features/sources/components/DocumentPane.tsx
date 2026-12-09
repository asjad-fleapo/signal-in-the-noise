import { useMemo, type Ref } from "react";
import { useLang } from "@/i18n";
import type { SourceView } from "@/types";
import { citedPages, type Highlight } from "./doc";
import PageNavigator from "./PageNavigator";
import PaperPage from "./PaperPage";

interface Props {
  view: SourceView;
  list: Highlight[];
  focusIndex: number;
  focusRef: Ref<HTMLElement>;
  onFocus: (index: number) => void;
}

/**
 * Left column (spec 06 §3): the page navigator over the desk of paper pages. Every page the API returned is
 * shown (spec shortcut: no folding); the current page follows the highlight in focus (shortcut: no scroll
 * tracking).
 */
export default function DocumentPane({ view, list, focusIndex, focusRef, onFocus }: Props) {
  const { t } = useLang();
  const { source } = view;
  const focus = list.at(focusIndex);
  const cited = useMemo(() => citedPages(list), [list]);
  const byPage = useMemo(() => {
    const m = new Map<number, Map<number, Highlight>>();
    for (const h of list) {
      const blocks = m.get(h.page) ?? new Map<number, Highlight>();
      blocks.set(h.block, h);
      m.set(h.page, blocks);
    }
    return m;
  }, [list]);
  const pages = useMemo(() => [...view.pages].sort((a, b) => a.page - b.page), [view.pages]);

  const step = (to: number) => {
    if (to >= 0 && to < list.length) onFocus(to);
  };

  return (
    <section className="card overflow-hidden flex flex-col min-h-0" aria-label={t("sources.docAria")}>
      <PageNavigator
        pages={source.pages}
        citedPages={cited}
        list={list}
        current={focus?.page ?? pages.at(0)?.page ?? null}
        highlightIndex={focusIndex}
        onPage={(p) => {
          step(list.findIndex((h) => h.page === p));
        }}
        onPrevHighlight={() => {
          step(focusIndex - 1);
        }}
        onNextHighlight={() => {
          step(focusIndex + 1);
        }}
      />
      <div
        className="desk relative flex-1 min-h-0 overflow-y-auto px-6 py-4"
        role="region"
        aria-label={t("sources.deskAria")}
        // The desk is a scroll region: it must take keyboard focus so arrow keys can scroll it (spec 06 §9).
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        tabIndex={0}
      >
        {list.length === 0 && <p className="mb-3 text-[13px] font-semibold text-muted">{t("sources.noHighlights")}</p>}
        {pages.map((p) => (
          <PaperPage
            key={p.page}
            page={p.page}
            runningHead={source.publisher}
            numbered={source.pages !== null}
            blocks={p.blocks}
            marks={byPage.get(p.page) ?? new Map<number, Highlight>()}
            focusKey={focus?.key ?? null}
            focusRef={focusRef}
            onFocus={(h) => {
              step(list.findIndex((x) => x.key === h.key));
            }}
          />
        ))}
      </div>
    </section>
  );
}
