import { Fragment } from "react";
import { useLang } from "@/i18n";
import { AGENT_LABELS, kit } from "@/i18n/labels";
import type { Claim, Receipt, Turn } from "@/types";
import AgentAvatar from "./AgentAvatar";
import ReceiptChip from "./ReceiptChip";
import SupportBadge from "./SupportBadge";

interface Props {
  turn: Turn;
  /** Claims of the whole doc; the bubble shows the ones in `turn.claim_ids`. */
  claims: Claim[];
  /** Receipts of the whole doc; the bubble shows the ones in `turn.receipts`. */
  receipts: Receipt[];
  /** Show the agent writing instead of its text. */
  typing?: boolean;
  /** Receipt label whose drawer is open. */
  activeReceipt?: string | null;
  onReceipt?: (label: string) => void;
}

/** Receipts cited by the turn; a missing one is skipped with a warning, never drawn as a dead chip. */
function citedReceipts(labels: string[], receipts: Receipt[]): Receipt[] {
  return labels.flatMap((label) => {
    const r = receipts.find((x) => x.label === label);
    if (!r) console.warn(`receipt ${label} is missing`);
    return r ? [r] : [];
  });
}

/** One agent turn: who said it (in words), the bubble, support badges for its claims, then its receipts. */
export default function ChatBubble({ turn, claims, receipts, typing = false, activeReceipt, onReceipt }: Props) {
  const { lang } = useLang();
  const agent = AGENT_LABELS[turn.agent];
  const name = agent.name[lang];
  const own = claims.filter((c) => turn.claim_ids.includes(c.id));
  const cited = citedReceipts(turn.receipts, receipts);

  return (
    <article className="turn" aria-label={name}>
      <AgentAvatar agent={turn.agent} className="av" />
      <div className="min-w-0">
        <p className="who">
          {name} <small>{agent.role[lang]}</small>
        </p>
        {typing ? (
          <div className={`bub ${agent.bubble} typing text-muted`} role="status">
            <span className="sr-only">{kit("typing", lang, { name })}</span>
            <i aria-hidden="true" />
            <i aria-hidden="true" />
            <i aria-hidden="true" />
          </div>
        ) : (
          <>
            <div className={`bub ${agent.bubble}`}>{turn.text}</div>
            {own.length > 0 && (
              <p className="mt-1.5 text-[12px] text-muted flex flex-wrap items-center gap-1.5">
                {own.map((c) => (
                  <Fragment key={c.id}>
                    <SupportBadge support={c.support} />
                    {c.support === "reworded" && c.original_text && (
                      <span>{kit("wasText", lang, { text: c.original_text })}</span>
                    )}
                  </Fragment>
                ))}
              </p>
            )}
            {cited.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="why uppercase">{kit("why", lang)}</span>
                {cited.map((r) => (
                  <ReceiptChip
                    key={r.label}
                    label={r.label}
                    chip={r.chip}
                    isNew={r.is_new}
                    active={activeReceipt === r.label}
                    onOpen={(l) => onReceipt?.(l)}
                  />
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </article>
  );
}
