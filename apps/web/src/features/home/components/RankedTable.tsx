import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Run } from "@/types";
import { averageChance, collapse, type RankedRow as Row } from "./homeModel";
import RankedRow from "./RankedRow";

interface Props {
  rows: Row[];
  run: Run;
  /** Chips beside the average: "from run #7", "38 of 40 done", "as of 15:30 IST". */
  chips: string[];
  /** Shown between the table and the guardrail line (the partial-run banner). */
  banner?: ReactNode;
}

/**
 * "Today's 40 chances, ranked": a real table of every stock, collapsed to ranks 1–5, a "+N more in the middle"
 * row and the last 3. The bottom three get the same weight as the top five. "Show all" expands in place and
 * the card scrolls inside itself; focus follows the toggle button.
 */
export default function RankedTable({ rows, run, chips, banner }: Props) {
  const { t, lang } = useLang();
  const [expanded, setExpanded] = useState(false);
  const toggled = useRef(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const bodyId = useId();
  const view = collapse(rows);
  const avg = averageChance(rows);

  useEffect(() => {
    if (toggled.current) toggleRef.current?.focus();
  }, [expanded]);

  const toggle = () => {
    toggled.current = true;
    setExpanded((e) => !e);
  };

  const toggleButton = (label: ReactNode) => (
    <button
      ref={toggleRef}
      type="button"
      aria-expanded={expanded}
      aria-controls={bodyId}
      onClick={toggle}
      className="my-1.5 w-full h-9 rounded-xl bg-mist flex items-center justify-center gap-2 text-[13.5px] font-bold text-wait-deep"
    >
      {label}
    </button>
  );

  const shown = expanded || !view.middle ? rows : view.top;

  return (
    <section className="card mt-4 p-5" aria-labelledby={`${bodyId}-title`}>
      <div className="flex items-start justify-between gap-3 min-h-[46px]">
        <div className="min-w-0">
          <h2 id={`${bodyId}-title`} className="text-[19px] font-extrabold leading-tight">
            {t("home.tableTitle", { n: rows.length })}
          </h2>
          <p className="text-[13px] text-muted font-semibold">
            {t("home.tableSub", { date: dateLong(run.resolves_on, lang), weeks: run.horizon_weeks })}
          </p>
        </div>
        <div className="flex flex-wrap justify-end gap-1.5">
          {chips.map((chip) => (
            <span
              key={chip}
              className="rounded-full bg-skep-soft text-skep-deep text-[12px] font-bold px-3 py-1.5 num whitespace-nowrap"
            >
              {chip}
            </span>
          ))}
          {avg !== null ? (
            <span className="rounded-full bg-mist text-wait-deep text-[12px] font-bold px-3 py-1.5 num whitespace-nowrap">
              {t("home.average", { avg })}
            </span>
          ) : null}
        </div>
      </div>

      <div className={expanded ? "mt-3 max-h-[412px] overflow-y-auto" : "mt-3"}>
        <table className="w-full table-fixed border-collapse">
          <colgroup>
            <col className="w-[34px]" />
            <col />
            <col className="w-[108px]" />
            <col className="w-[184px]" />
            <col className="w-[96px]" />
            <col className="w-[84px]" />
          </colgroup>
          <thead className={expanded ? "sticky top-0 bg-white z-10" : undefined}>
            <tr className="h-7 text-[11px] font-extrabold uppercase tracking-[.06em] text-muted border-b border-line text-left whitespace-nowrap">
              <th scope="col" className="pl-1 font-extrabold">
                {t("home.colRank")}
              </th>
              <th scope="col" className="font-extrabold">
                {t("home.colStock")}
              </th>
              <th scope="col" className="text-right font-extrabold">
                {t("home.colPrice")}
              </th>
              <th scope="col" className="pl-3 font-extrabold">
                {t("home.colChance")}
              </th>
              <th scope="col" className="font-extrabold">
                {t("home.colRange")}
              </th>
              <th scope="col">
                <span className="sr-only">{t("home.colWhy")}</span>
              </th>
            </tr>
          </thead>
          <tbody id={bodyId}>
            {shown.map((row) => (
              <RankedRow key={row.forecast.ticker} row={row} />
            ))}
            {view.middle && !expanded ? (
              <tr>
                <td colSpan={6}>
                  {toggleButton(
                    <>
                      <Icon id="i-down" className="w-4 h-4" />
                      {t("home.middle", { n: view.middle.count })}{" "}
                      <span className="font-semibold text-muted">
                        {t("home.middleRanks", { from: view.middle.from, to: view.middle.to })}
                      </span>
                      <span className="text-dost">· {t("home.showAll", { n: rows.length })}</span>
                    </>,
                  )}
                </td>
              </tr>
            ) : null}
            {view.middle && !expanded
              ? view.bottom.map((row) => <RankedRow key={row.forecast.ticker} row={row} />)
              : null}
          </tbody>
        </table>
      </div>
      {view.middle && expanded
        ? toggleButton(
            <>
              <Icon id="i-down" className="w-4 h-4 rotate-180" />
              <span className="text-dost">{t("home.showFewer")}</span>
            </>,
          )
        : null}
      {banner}
      <p className="gr mt-2.5">
        <Icon id="i-cap" />
        <span>
          <b>{t("home.tableGuardLead")}</b> {t("home.tableGuard")}
        </span>
      </p>
    </section>
  );
}
