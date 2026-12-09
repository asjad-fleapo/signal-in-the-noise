import ChatBubble from "@/components/ui/ChatBubble";
import { useLang } from "@/i18n";
import { AGENT_LABELS } from "@/i18n/labels";
import type { Receipt } from "@/types";
import { MAX_VISIBLE_TURNS } from "./constants";
import type { LiveTurn } from "./shockReducer";

interface Props {
  /** The stock being re-thought now (the ticker of the latest turn). */
  ticker: string;
  turns: LiveTurn[];
  /** New receipts from this shock; bubbles cite them by label. */
  receipts: Receipt[];
  /** Earlier stocks, folded to one line each ("HDFC Bank: 3 messages"). */
  earlier?: { name: string; n: number }[];
  activeReceipt?: string | null;
  onReceipt?: (label: string) => void;
}

/**
 * The team's live chat for one stock: typing dots first, then the whole turn. Agent text is an opinion in
 * a named bubble and is rendered as plain text. Only the latest bubbles stay, so the column never scrolls.
 */
export default function LiveDebate({ ticker, turns, receipts, earlier = [], activeReceipt = null, onReceipt }: Props) {
  const { t, lang } = useLang();
  const hidden = Math.max(0, turns.length - MAX_VISIBLE_TURNS);
  const visible = turns.slice(hidden);
  return (
    <section
      className="card !rounded-[22px] p-4 flex flex-col gap-3.5 min-h-0 overflow-hidden"
      aria-label={t("shock.chatAria")}
      aria-live="polite"
      data-ticker={ticker}
    >
      {(earlier.length > 0 || hidden > 0) && (
        <p className="text-[12.5px] font-semibold text-muted">
          {[
            ...earlier.map((e) => t("shock.earlier", { name: e.name, n: e.n })),
            ...(hidden > 0 ? [t("shock.olderTurns", { n: hidden })] : []),
          ].join(" · ")}
        </p>
      )}
      {visible.map((turn) => (
        <div key={turn.id}>
          <ChatBubble
            turn={turn}
            claims={[]}
            receipts={receipts}
            typing={turn.typing}
            activeReceipt={activeReceipt}
            onReceipt={onReceipt}
          />
          {turn.typing && (
            <p className="hidden motion-reduce:block ml-11 text-[13px] text-muted font-semibold" aria-hidden="true">
              {t("shock.typingLine", { name: AGENT_LABELS[turn.agent].name[lang] })}
            </p>
          )}
          {turn.excluded && turn.excluded.length > 0 && (
            <p className="ml-11 mt-1 text-[12.5px] text-muted font-semibold">
              {t("shock.postsIgnored", { n: turn.excluded.length })}
            </p>
          )}
        </div>
      ))}
    </section>
  );
}
