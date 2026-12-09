import { useLang } from "@/i18n";
import { AGENT_LABELS } from "@/i18n/labels";
import type { Agent } from "@/types";

interface Props {
  agent: Agent;
  size?: number;
  /** Announce the agent's name; leave false when the name is already written next to it. */
  labelled?: boolean;
  className?: string;
}

/** One of the four agent faces from the sprite (`#av-bull` …). */
export default function AgentAvatar({ agent, size = 34, labelled = false, className }: Props) {
  const { lang } = useLang();
  const { avatar, name } = AGENT_LABELS[agent];
  const a11y = labelled ? { role: "img", "aria-label": name[lang] } : { "aria-hidden": true };
  return (
    <svg width={size} height={size} className={className} {...a11y}>
      <use href={`#${avatar}`} />
    </svg>
  );
}
