import type { Ref } from "react";
import { useLang } from "@/i18n";
import { type Highlight, splitQuote, type ViewBlock } from "./doc";
import MarginTag from "./MarginTag";

interface Props {
  page: number;
  /** Publisher line printed at the top left of the sheet. */
  runningHead: string;
  /** False for a web page (`source.pages === null`): no page number in the head. */
  numbered: boolean;
  blocks: ViewBlock[];
  /** Highlights on this page, keyed by block index. */
  marks: Map<number, Highlight>;
  focusKey: string | null;
  /** Receives the focused `<mark>`, so the page can scroll to it and move focus there. */
  focusRef: Ref<HTMLElement>;
  onFocus: (h: Highlight) => void;
}

/**
 * One stored page as a sheet of paper (spec 06 §3). Document text is untrusted data: it is rendered as text
 * nodes only, and the quote range is wrapped in a real `<mark>`.
 */
export default function PaperPage({ page, runningHead, numbered, blocks, marks, focusKey, focusRef, onFocus }: Props) {
  const { t } = useLang();
  const headingId = `page-${String(page)}-title`;
  return (
    <article className="paper" aria-labelledby={headingId} data-page={page}>
      <h2 id={headingId} className="sr-only">
        {numbered ? t("sources.pageAria", { n: page }) : t("sources.webPage")}
      </h2>
      <div className="runhead" aria-hidden="true">
        <span>{runningHead}</span>
        {numbered && <span className="num">{page}</span>}
      </div>
      {blocks.map((b, i) => {
        const h = marks.get(i);
        const focused = h?.key === focusKey;
        const parts = h ? splitQuote(b.text, b.quote_start, b.quote_end) : { before: b.text, quote: null, after: "" };
        const Tag = b.kind === "heading" ? "h3" : "p";
        return (
          <Tag key={b.passage_id ?? `b${String(i)}`}>
            {h && (
              <MarginTag
                label={h.label}
                focused={focused}
                onSelect={() => {
                  onFocus(h);
                }}
              />
            )}
            {parts.before}
            {parts.quote !== null && (
              <mark
                className={focused ? "hl focus" : "hl"}
                data-receipt={h?.label}
                ref={focused ? focusRef : undefined}
                tabIndex={focused ? -1 : undefined}
              >
                {parts.quote}
              </mark>
            )}
            {parts.after}
          </Tag>
        );
      })}
    </article>
  );
}
