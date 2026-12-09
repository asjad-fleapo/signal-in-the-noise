import { Link } from "react-router";
import AgentAvatar from "@/components/ui/AgentAvatar";
import { Icon } from "@/components/ui/Sprite";
import SupportBadge from "@/components/ui/SupportBadge";
import { useLang } from "@/i18n";
import { AGENT_LABELS } from "@/i18n/labels";
import type { Agent } from "@/types";
import { claimHref, type Highlight, type UsedInRow } from "./doc";

/** The next receipt the switch offers, with how many answers use it. */
export interface SwitchTarget {
  highlight: Highlight;
  count: number;
}

interface Props {
  /** Rows for the highlight in focus, the query's ticker first. */
  items: UsedInRow[];
  focus: Highlight | undefined;
  /** Where "See them in the research" goes; null hides it. */
  researchHref: string | null;
  next: SwitchTarget | null;
  onFocus: (h: Highlight) => void;
}

const WHO_TONE: Record<Agent | "research", string> = {
  bull: "text-bull-deep",
  bear: "text-bear-deep",
  skeptic: "text-skep-deep",
  judge: "text-dost-deep",
  research: "text-muted",
};

/** "Used in 3 answers" (spec 06 §3): every published claim that cites the passage in focus. */
export default function UsedInList({ items, focus, researchHref, next, onFocus }: Props) {
  const { t, lang } = useLang();
  const n = items.length;
  const heading = n === 1 ? t("sources.usedInOne") : t("sources.usedIn", { n });
  return (
    <section className="card p-3.5 min-h-0 flex flex-col" aria-labelledby="source-used-title">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="source-used-title" className="text-[15px] font-extrabold">
          {heading}
        </h2>
        {focus && (
          <span className="text-[12px] font-bold text-dost-deep bg-dost-soft rounded-lg px-2 py-0.5 num whitespace-nowrap">
            {t("sources.labelPage", { label: focus.label, page: focus.page })}
          </span>
        )}
      </div>
      {n === 0 ? (
        <p className="mt-2 text-[13px] text-muted">{t("sources.usedInNone")}</p>
      ) : (
        <ul className="mt-2 divide-y divide-line overflow-y-auto min-h-0">
          {items.map((row) => (
            <li key={`${row.ticker}:${row.claim_id}:${row.label}`} className="py-2 flex items-start gap-2.5">
              {row.agent === "research" ? (
                <span className="w-6 h-6 rounded-full bg-dost-soft text-dost grid place-items-center flex-none mt-0.5">
                  <Icon id="i-search" className="w-3.5 h-3.5" />
                </span>
              ) : (
                <AgentAvatar agent={row.agent} size={24} className="flex-none mt-0.5" />
              )}
              <Link
                to={claimHref(row.ticker, row.claim_id)}
                className="flex-1 min-w-0 text-[13.5px] leading-snug rounded-md"
              >
                <span className={`block text-[11.5px] font-bold ${WHO_TONE[row.agent]}`}>
                  {row.agent === "research"
                    ? t("sources.found", { ticker: row.ticker })
                    : t("sources.said", { ticker: row.ticker, agent: AGENT_LABELS[row.agent].name[lang] })}
                </span>
                <span className="line-clamp-2" lang="en">
                  {row.claim_text}
                </span>
              </Link>
              <span className="mt-0.5 flex-none">
                <SupportBadge support={row.support} />
              </span>
            </li>
          ))}
        </ul>
      )}
      {(researchHref !== null || next !== null) && (
        <div className="mt-2 flex items-center justify-between gap-2 text-[13px] font-bold">
          {researchHref !== null ? (
            <Link to={researchHref} className="text-dost flex items-center gap-1 rounded-md">
              {t("sources.seeResearch")}
              <Icon id="i-arrow" className="w-4 h-4" />
            </Link>
          ) : (
            <span />
          )}
          {next !== null && (
            <button
              type="button"
              className="text-muted flex items-center gap-1 rounded-md hover:text-ink"
              onClick={() => {
                onFocus(next.highlight);
              }}
            >
              {t("sources.switchTo", { label: next.highlight.label, page: next.highlight.page, n: next.count })}
              <Icon id="i-chev" className="w-4 h-4" />
            </button>
          )}
        </div>
      )}
    </section>
  );
}
