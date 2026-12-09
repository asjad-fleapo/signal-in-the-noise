import { Link } from "react-router";
import AgentAvatar from "@/components/ui/AgentAvatar";
import ChatBubble from "@/components/ui/ChatBubble";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { Agent, Research, Turn } from "@/types";

interface Props {
  research: Research;
  activeReceipt: string | null;
  onReceipt: (label: string) => void;
  onSeeVerdict: () => void;
}

const DEBATERS: Agent[] = ["bull", "bear", "skeptic"];

/** The agent who speaks next while a run is going, or the Judge once all three have spoken. */
function nextSpeaker(turns: Turn[]): Agent {
  return DEBATERS.find((a) => !turns.some((x) => x.agent === a)) ?? "judge";
}

/** Right card on the team tab: one bubble per turn, the ignored-posts badge, then the Judge (spec 03 Logic 8-9). */
export default function TeamChat({ research, activeReceipt, onReceipt, onSeeVerdict }: Props) {
  const { t } = useLang();
  const running = research.status === "running";
  const ready = research.verdict !== null;
  const turns = research.turns.filter((x) => x.agent !== "judge");
  const spoke = new Set(turns.map((x) => x.agent)).size;
  const typing = !ready && running ? nextSpeaker(turns) : null;
  const judge: Turn = {
    id: "judge",
    agent: "judge",
    round: 0,
    text: t("research.judgeReady"),
    claim_ids: [],
    receipts: [],
  };
  const typingTurn = typing && { ...judge, id: `typing-${typing}`, agent: typing, text: "" };

  return (
    <section className="card p-5 flex flex-col min-h-0" aria-labelledby="chat-title">
      <div className="flex items-center justify-between gap-3">
        <h2 id="chat-title" className="text-[19px] font-extrabold leading-tight">
          {t("research.chatTitle")}
        </h2>
        <div className="flex items-center gap-2.5">
          <span className="text-[12.5px] font-semibold text-muted">
            {t(ready ? "research.chatSpoke" : "research.chatTalking", { n: spoke })}
          </span>
          <span className="flex -space-x-2" aria-hidden="true">
            {[...DEBATERS, "judge" as const].map((a) => (
              <AgentAvatar key={a} agent={a} size={28} className="rounded-full ring-2 ring-white" />
            ))}
          </span>
        </div>
      </div>
      <ol
        className="mt-3.5 space-y-3.5 overflow-y-auto min-h-0 flex-1"
        aria-label={t("research.chatAria")}
        aria-live={running ? "polite" : undefined}
      >
        {turns.map((turn) => (
          <li key={turn.id}>
            <ChatBubble
              turn={turn}
              claims={research.claims}
              receipts={research.receipts}
              activeReceipt={activeReceipt}
              onReceipt={onReceipt}
            />
            {turn.excluded && turn.excluded.length > 0 && (
              <Link
                to={`/news?ticker=${encodeURIComponent(research.ticker)}&trust=rejected`}
                className="tb tb-fake ml-[46px] mt-1.5 text-[11.5px]! min-h-8"
              >
                <span className="ic">
                  <Icon id="i-x" />
                </span>
                {turn.excluded.length === 1
                  ? t("research.ignoredOne")
                  : t("research.ignored", { n: turn.excluded.length })}
              </Link>
            )}
          </li>
        ))}
        {typingTurn && (
          <li>
            <ChatBubble turn={typingTurn} claims={[]} receipts={[]} typing />
          </li>
        )}
        {ready && (
          <li>
            <ChatBubble turn={judge} claims={[]} receipts={[]} />
          </li>
        )}
      </ol>
      <button
        type="button"
        className="mt-4 btn-pri w-full h-12 flex items-center justify-center gap-2 text-[16px]"
        disabled={!ready}
        onClick={onSeeVerdict}
      >
        {ready ? t("research.seeVerdict") : t("research.stillTalking")}
        <Icon id="i-chev" className="w-4 h-4" />
      </button>
    </section>
  );
}
