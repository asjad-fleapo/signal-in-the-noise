import AgentAvatar from "@/components/ui/AgentAvatar";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

interface Props {
  forPoints: string[];
  againstPoints: string[];
}

/** One column of points: at most 3, in server order, each with an arrow icon (spec 04 Logic 7). */
function Column({ title, points, up }: { title: string; points: string[]; up: boolean }) {
  return (
    <div className={up ? "" : "border-l border-line pl-5"}>
      <h3 className="text-[15px] font-extrabold flex items-center gap-2">
        <AgentAvatar agent={up ? "bull" : "bear"} size={28} />
        {title}
      </h3>
      <ul className="mt-2.5 space-y-2 text-[13.5px] font-medium leading-snug">
        {points.slice(0, 3).map((p) => (
          <li key={p} className="flex gap-2">
            <Icon
              id={up ? "i-tri-up" : "i-tri-down"}
              className={`w-4 h-4 mt-0.5 flex-none ${up ? "text-bull-deep" : "text-bear-deep"}`}
            />
            <span>{p}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** What pushes the chance up and what holds it back, side by side. */
export default function ForAgainst({ forPoints, againstPoints }: Props) {
  const { t } = useLang();
  return (
    <section
      className="card p-5 grid grid-cols-2 gap-5"
      aria-label={`${t("research.forTitle")} · ${t("research.againstTitle")}`}
    >
      <Column title={t("research.forTitle")} points={forPoints} up />
      <Column title={t("research.againstTitle")} points={againstPoints} up={false} />
    </section>
  );
}
