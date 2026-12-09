import AgentAvatar from "@/components/ui/AgentAvatar";
import { Icon } from "@/components/ui/Sprite";
import SupportBadge from "@/components/ui/SupportBadge";
import { useLang } from "@/i18n";
import type { Claim } from "@/types";

const SPEAKER = {
  research: "research.saidResearch",
  bull: "research.saidBull",
  bear: "research.saidBear",
  skeptic: "research.saidSkeptic",
  judge: "research.saidJudge",
} as const;

/** "Used in N answers": every published claim that leans on this receipt, with its support badge. */
export default function ReceiptClaims({ claims }: { claims: Claim[] }) {
  const { t } = useLang();
  const heading =
    claims.length === 0
      ? t("research.usedInNone")
      : claims.length === 1
        ? t("research.usedInOne")
        : t("research.usedInMany", { n: claims.length });
  return (
    <section className="mt-4" aria-labelledby="rc-used">
      <h3 id="rc-used" className="text-[14px] font-extrabold">
        {heading}{" "}
        {claims.length > 0 && <span className="text-[12px] text-muted font-medium">{t("research.checkedAgain")}</span>}
      </h3>
      <ul className="mt-2 space-y-2 max-h-[220px] overflow-y-auto">
        {claims.map((c) => (
          <li key={c.id} className="flex items-start gap-2.5">
            {c.agent === "research" ? (
              <span className="size-[30px] rounded-full bg-dost-soft text-dost grid place-items-center flex-none">
                <Icon id="i-search" className="w-4 h-4" />
              </span>
            ) : (
              <AgentAvatar agent={c.agent} size={30} />
            )}
            <div className="min-w-0 flex-1">
              <p className="text-[12px] text-muted font-bold">{t(SPEAKER[c.agent])}</p>
              <p className="text-[14px] font-medium leading-snug">{c.text}</p>
            </div>
            <SupportBadge support={c.support} />
          </li>
        ))}
      </ul>
    </section>
  );
}
