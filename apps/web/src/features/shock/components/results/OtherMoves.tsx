import { Link } from "react-router";
import { useLang } from "@/i18n";
import type { ShockDiff } from "@/types";
import { OTHERS_MAX, UNIVERSE } from "./resultModel";

interface Props {
  /** The moved stocks after the hero, largest move first. */
  diffs: ShockDiff[];
  /** How many stocks the shock re-thought in all (hero included). */
  rethought: number;
}

/** "Others moved a little": up to three rows (▲/▼ and numbers, never colour alone), then the rest as counts. */
export default function OtherMoves({ diffs, rethought }: Props) {
  const { t } = useLang();
  const rows = diffs.slice(0, OTHERS_MAX);
  const more = diffs.length - rows.length;
  return (
    <section className="card !rounded-[20px] p-3.5 flex flex-col" aria-labelledby="shock-others">
      <h3 id="shock-others" className="text-[14px] font-extrabold">
        {t("shockResult.othersTitle")}
      </h3>
      {rows.length === 0 ? (
        <p className="mt-1.5 text-[13.5px] font-semibold">{t("shockResult.othersNone")}</p>
      ) : (
        <ul className="mt-1 flex flex-col">
          {rows.map((d) => {
            const up = d.after > d.before;
            return (
              <li key={d.ticker}>
                <Link
                  to={`/research/${encodeURIComponent(d.ticker)}?tab=verdict`}
                  className="flex items-center justify-between gap-2 rounded-lg px-1 py-1 text-[14px] font-bold hover:bg-mist"
                  aria-label={t("shockResult.othersRowAria", { name: d.name, before: d.before, after: d.after })}
                >
                  <span className="truncate">{d.name}</span>
                  <span className="num whitespace-nowrap">
                    <span className="text-muted">{d.before}</span> → {d.after}{" "}
                    <span className={up ? "up" : "down"}>
                      {up ? "▲" : "▼"} {Math.abs(d.after - d.before)}
                    </span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
      {more > 0 && <p className="mt-1 text-[13px] font-semibold">{t("shockResult.othersMore", { n: more })}</p>}
      <p className="mt-auto pt-1.5 text-[13px] font-semibold text-muted">
        {t("shockResult.othersRest", { n: Math.max(0, UNIVERSE - rethought) })}
      </p>
    </section>
  );
}
