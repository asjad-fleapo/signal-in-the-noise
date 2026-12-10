import { useId, useState } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { dayMonth, pct } from "@/lib/format";
import type { PendingTrade } from "@/types";
import { nextFillDate } from "./bookModel";

/** How many waiting changes the collapsed line names before "+N more". */
export const PREVIEW = 2;
/** Holdings-table rows the collapsed line takes the room of (the table shows that many fewer). */
export const LINE_ROWS = 3;

const SIDE = {
  add: { key: "portfolio.queuedAdd", glyph: "▲", cls: "text-bull-deep bg-bull-soft" },
  trim: { key: "portfolio.queuedTrim", glyph: "▼", cls: "text-bear-deep bg-bear-soft" },
} as const;

/**
 * Paper trades waiting for their fill close (spec 15 Logic: "1 change waiting: HDFC Bank 6% → 3%, fills at the
 * close on 10 Dec."). The holdings table shows filled weights only, so without this line a new practice change,
 * or a whole queued rebalance, would look like nothing happened. Collapsed it names the newest changes; "Show the
 * changes" opens the full list, a keyboard-scrollable region. Add / trim is said in words and a glyph, never colour.
 */
export default function QueuedTrades({ queued }: { queued: readonly PendingTrade[] }) {
  const { t, lang } = useLang();
  const [open, setOpen] = useState(false);
  const listId = useId();
  const next = nextFillDate(queued);
  if (next === null) return null;
  const date = dayMonth(next, lang);
  const extra = queued.length - PREVIEW;
  return (
    <div className="mx-2 mt-1 mb-1 rounded-lg bg-wait-soft px-2.5 py-1.5 text-[12.5px] flex-none">
      <p className="flex items-center gap-1.5 text-wait-deep">
        <Icon id="i-hourglass" className="w-4 h-4 flex-none" />
        <b className="truncate">
          {queued.length === 1
            ? t("portfolio.queuedOne", { date })
            : t("portfolio.queuedMany", { n: queued.length, date })}
        </b>
        <button
          type="button"
          className="ml-auto flex-none font-bold text-dost rounded focus-visible:outline-2 focus-visible:outline-dost"
          aria-expanded={open}
          aria-controls={listId}
          onClick={() => {
            setOpen((o) => !o);
          }}
        >
          {open ? t("portfolio.queuedHide") : t("portfolio.queuedShow")}
        </button>
      </p>
      {open ? (
        <div
          id={listId}
          role="region"
          aria-label={t("portfolio.queuedListAria")}
          className="mt-1 max-h-[118px] overflow-y-auto rounded focus-visible:outline-2 focus-visible:outline-dost"
          // A scroll region with nothing focusable inside: it must take keyboard focus so arrow keys can scroll it.
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
          tabIndex={0}
        >
          <ul>
            {queued.map((q) => (
              <QueuedRow key={`${q.ticker}-${q.at}`} trade={q} />
            ))}
          </ul>
        </div>
      ) : (
        <p className="mt-0.5 text-muted truncate num">
          {queued
            .slice(0, PREVIEW)
            .map((q) => `${q.name} ${move(q)}`)
            .join(" · ")}
          {extra > 0 ? ` · ${t("portfolio.queuedMore", { n: extra })}` : ""}
          {" — "}
          {t("portfolio.queuedWhy")}
        </p>
      )}
    </div>
  );
}

function QueuedRow({ trade }: { trade: PendingTrade }) {
  const { t, lang } = useLang();
  const side = SIDE[trade.side];
  const date = dayMonth(trade.fill_date, lang);
  return (
    <li className="flex items-center gap-2 h-[22px] border-b border-[#E6E2EE] last:border-b-0 num">
      <span className={`inline-flex items-center gap-1 rounded-full px-1.5 text-[11px] font-extrabold ${side.cls}`}>
        <span aria-hidden="true">{side.glyph}</span>
        {t(side.key)}
      </span>
      <b className="truncate">{trade.name}</b>
      <span>{move(trade)}</span>
      <span className="ml-auto text-muted whitespace-nowrap">{t("portfolio.queuedFills", { date })}</span>
    </li>
  );
}

/** "0% → 3.8%": filled weight to target. */
function move(trade: PendingTrade): string {
  return `${pct(trade.from_pct, 1, false)} → ${pct(trade.to_pct, 1, false)}`;
}
