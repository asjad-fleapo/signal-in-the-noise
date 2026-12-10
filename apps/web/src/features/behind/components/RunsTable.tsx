import { Link } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { Run } from "@/types";
import { fmtDuration, fmtInr, istHm } from "./format";
import { MAX_ROWS, type Tone, lastRuns, runOutcome, runTarget } from "./model";

const TONE_CLASS: Record<Tone, string> = {
  ok: "text-bull-deep",
  bad: "text-bear-deep",
  trick: "text-skep-deep",
  wait: "text-wait-deep",
};

interface Props {
  /** GET /api/runs (newest first), or null while loading. */
  runs: readonly Run[] | null;
}

/**
 * "Last runs" (spec 19 §5 rule 9): the newest four runs, oldest at the top, as a real table. The run name in each
 * row is a link (full run → report card, shock → its result page), so rows are reachable by Tab and open on Enter.
 */
export default function RunsTable({ runs }: Props) {
  const { t, lang } = useLang();
  const rows = runs === null ? null : lastRuns(runs);

  return (
    <table className="ledger mt-1 [&_td]:!py-[5px] [&_th]:!py-2 [&_td]:!px-2 [&_th]:!px-2">
      <thead>
        <tr>
          <th scope="col">{t("behind.colRun")}</th>
          <th scope="col" className="!text-right">
            {t("behind.colCalls")}
          </th>
          <th scope="col" className="!text-right">
            {t("behind.colCost")}
          </th>
          <th scope="col" className="!text-right">
            {t("behind.colTime")}
          </th>
        </tr>
      </thead>
      <tbody className="num">
        {rows === null
          ? Array.from({ length: MAX_ROWS }, (_, i) => (
              <tr key={i}>
                <td colSpan={4}>
                  <Skeleton h={38} w="100%" decorative={i > 0} />
                </td>
              </tr>
            ))
          : null}
        {rows?.length === 0 ? (
          <tr>
            <td colSpan={4} className="text-muted font-semibold">
              {t("behind.runsEmpty")}
            </td>
          </tr>
        ) : null}
        {rows?.map((run) => {
          const out = runOutcome(run);
          const to = runTarget(run);
          const name =
            run.kind === "shock" && run.shock
              ? `${run.shock.id} · ${run.shock.title}`
              : `#${String(run.id)} · ${t("behind.kindFull")}`;
          const when = run.committed_at ?? run.started_at;
          return (
            <tr key={run.id} data-testid={`run-${String(run.id)}`}>
              <td className="max-w-[300px]">
                <p className="font-extrabold text-[14.5px] truncate">
                  {to ? (
                    <Link to={to} className="hover:underline underline-offset-2">
                      {name}
                    </Link>
                  ) : (
                    name
                  )}{" "}
                  <span className="font-semibold text-muted text-[13px]">{istHm(when)}</span>
                </p>
                <p className={`text-[13px] font-semibold flex items-center gap-1 ${TONE_CLASS[out.tone]}`}>
                  <Icon id={out.icon} className="w-3.5 h-3.5 flex-none" />
                  <span className="truncate">{t(out.key, out.vars)}</span>
                </p>
              </td>
              <td className="!text-right font-extrabold text-[15px]">{run.cost.llm_calls}</td>
              <td className="!text-right font-extrabold text-[15px]">{fmtInr(run.cost.inr)}</td>
              <td className="!text-right font-bold text-[14px] whitespace-nowrap">
                {fmtDuration(run.cost.seconds, lang)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
