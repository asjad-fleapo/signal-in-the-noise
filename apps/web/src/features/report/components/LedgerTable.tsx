import { useMemo, type ReactNode } from "react";
import { Link } from "react-router";
import GuardrailLine from "@/components/ui/GuardrailLine";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { LedgerRow } from "@/types";
import { pageCount, toRowView, type RowView } from "./rowModel";

export const PAGE_SIZE = 8;

/** Column widths in px from spec 07 §3.3; the Version column takes the rest. */
const COLS = [68, 90, 110, 106, 104, 68, 74, 66] as const;

interface Props {
  rows: LedgerRow[];
  total: number;
  /** 1-based page. */
  page: number;
  loading: boolean;
  onPage: (page: number) => void;
  /** A row was hovered or focused: the chart's callout follows its first chance. */
  onSelect?: (row: RowView) => void;
  /** "Nothing here is scored until 6 Jan 2027." or null when the date is unknown. */
  notScored: string | null;
  /** Replaces the table and pager (empty or error card); the guardrail line stays. */
  replace?: ReactNode;
}

const STATUS = {
  open: { key: "report.statusOpen", cls: "bg-dost-soft text-dost-deep", icon: null },
  resolved_yes: { key: "report.statusYes", cls: "bg-bull-soft text-bull-deep", icon: "i-check" },
  resolved_no: { key: "report.statusNo", cls: "bg-wait-soft text-wait-deep", icon: "i-x" },
} as const;

/** One body row: struck previous version next to the current one when revised (spec 07, Logic 2–3). */
function Row({ v, onSelect }: { v: RowView; onSelect?: (row: RowView) => void }) {
  const { t } = useLang();
  const { current, prev } = v;
  const status = STATUS[v.status];
  const dir = v.delta < 0 ? "down" : "up";
  const chanceLabel = !prev
    ? t("report.chanceCell", { p: current.p_yes })
    : v.delta === 0
      ? t("report.chanceCellSame", { p: current.p_yes, was: prev.p_yes })
      : t("report.chanceCellRevised", {
          p: current.p_yes,
          was: prev.p_yes,
          dir: t(`report.${dir}`),
          delta: Math.abs(v.delta),
        });
  const [lo, hi] = current.band;
  const rangeLabel = prev
    ? t("report.rangeCellRevised", { lo, hi, oldLo: prev.band[0], oldHi: prev.band[1] })
    : t("report.rangeCell", { lo, hi });
  const earlier = v.earlier.map((e) => `v${String(e.version)}`).join(", ");
  const select = () => onSelect?.(v);

  return (
    <tr className={`relative ${prev ? "rev" : ""}`} onMouseEnter={select} onFocus={select}>
      <td className="num font-bold text-muted whitespace-nowrap">{v.id}</td>
      <td className="num">
        <p className="font-bold">{v.committedTime}</p>
        <p className="text-[11.5px] text-muted whitespace-nowrap">
          {v.committedSub.kind === "v1At" ? t("report.v1At", { time: v.committedSub.time }) : v.committedSub.date}
        </p>
      </td>
      <td>
        <Link
          to={`/research/${encodeURIComponent(v.ticker)}?tab=verdict`}
          aria-label={t("report.openResearch", { name: v.name })}
          className="block font-bold truncate rounded after:absolute after:inset-0 after:content-[''] focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:outline-dost focus-visible:after:-outline-offset-2 focus-visible:after:rounded-lg"
        >
          {v.name}
        </Link>
        <p className="text-[11.5px] text-muted truncate">{v.ticker}</p>
      </td>
      <td className="text-muted text-[12px] leading-snug">
        <p className="line-clamp-2">{v.question}</p>
      </td>
      <td className="num whitespace-nowrap" aria-label={chanceLabel}>
        {prev ? (
          <>
            <span className="old" aria-label={t("report.was", { value: prev.p_yes })}>
              {prev.p_yes}
            </span>{" "}
            <span className="text-muted" aria-hidden="true">
              →
            </span>{" "}
          </>
        ) : null}
        <b className="text-[18px] text-dost">{current.p_yes}</b>
        {v.delta !== 0 ? (
          <span className={`ml-1 text-[11.5px] font-bold ${dir}`} aria-hidden="true">
            {v.delta < 0 ? "▼" : "▲"}
            {Math.abs(v.delta)}
          </span>
        ) : null}
      </td>
      <td className="num" aria-label={rangeLabel}>
        {prev ? (
          <p className="old text-[12px]">
            {prev.band[0]}–{prev.band[1]}
          </p>
        ) : null}
        <p className="font-semibold whitespace-nowrap">
          {lo}–{hi}
        </p>
      </td>
      <td className="num">
        <p className="font-bold">{v.sourceCount}</p>
        {v.newSources > 0 ? (
          <p className="text-[11.5px] text-coral-deep font-bold whitespace-nowrap">
            {t("report.newReceipts", { n: v.newSources })}
          </p>
        ) : null}
      </td>
      <td>
        <span className={`vchip gap-1 ${status.cls}`}>
          {status.icon ? <Icon id={status.icon} className="w-3 h-3" /> : null}
          {t(status.key)}
        </span>
      </td>
      <td>
        {prev ? (
          <>
            <p
              className="whitespace-nowrap"
              aria-label={t("report.versionRevised", { to: `v${String(current.version)}`, from: earlier })}
            >
              <span className="old text-[12px]">{earlier}</span>{" "}
              <span className="text-muted" aria-hidden="true">
                →
              </span>{" "}
              <span className="vchip bg-coral-soft text-coral-deep">v{current.version}</span>
            </p>
            {current.reason ? (
              <p className="text-[11.5px] text-muted font-semibold mt-0.5 truncate">{current.reason}</p>
            ) : null}
          </>
        ) : (
          <span className="vchip bg-wait-soft text-wait-deep">v{current.version}</span>
        )}
      </td>
    </tr>
  );
}

/** Placeholder rows of the same height, so nothing jumps when the page arrives. */
function SkeletonRows() {
  return (
    <>
      {Array.from({ length: PAGE_SIZE }, (_, i) => (
        <tr key={i} aria-hidden="true">
          {[...COLS, 0].map((_, j) => (
            <td key={j} className="h-[56px]">
              <Skeleton w="80%" h={14} decorative />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/**
 * The forecast ledger (spec 07 §3.3): a real table, ordered by ID, eight rows a page.
 * No control here can change or remove a forecast; a row only opens that stock's research verdict.
 */
export default function LedgerTable({ rows, total, page, loading, onPage, onSelect, notScored, replace }: Props) {
  const { t, lang } = useLang();
  const views = useMemo(() => rows.map((r) => toRowView(r, lang)), [rows, lang]);
  const pages = pageCount(total, PAGE_SIZE);

  return (
    <section className="card mt-2.5 p-2" aria-label={t("report.tableCaption")}>
      {replace ?? (
        <>
          <table
            className="ledger [&_th]:!p-2 [&_td]:!px-2 [&_td]:!py-2 [&_td_p]:leading-[1.3]"
            style={{ tableLayout: "fixed" }}
          >
            <caption className="sr-only">{t("report.tableCaption")}</caption>
            <colgroup>
              {COLS.map((w, i) => (
                <col key={i} style={{ width: w }} />
              ))}
              <col />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">{t("report.colId")}</th>
                <th scope="col">{t("report.colCommitted")}</th>
                <th scope="col">{t("report.colStock")}</th>
                <th scope="col">{t("report.colQuestion")}</th>
                <th scope="col">{t("report.colChance")}</th>
                <th scope="col">{t("report.colRange")}</th>
                <th scope="col">{t("report.colReceipts")}</th>
                <th scope="col">{t("report.colStatus")}</th>
                <th scope="col">{t("report.colVersion")}</th>
              </tr>
            </thead>
            <tbody aria-busy={loading}>
              {loading && views.length === 0 ? (
                <SkeletonRows />
              ) : (
                views.map((v) => <Row key={v.id} v={v} onSelect={onSelect} />)
              )}
            </tbody>
          </table>
          <nav className="h-10 px-2 flex items-center justify-between" aria-label={t("report.pagerAria")}>
            <p className="text-[13.5px] truncate">
              <b className="text-dost-deep">{t("report.showing", { shown: views.length, total })}</b>{" "}
              <span className="text-muted">{t("report.showingRest")}</span>
            </p>
            <div className="flex items-center gap-1.5 text-[13px] font-bold flex-none">
              <button
                type="button"
                className="w-8 h-8 rounded-xl bg-mist grid place-items-center disabled:opacity-50"
                disabled={page <= 1 || loading}
                aria-label={t("report.prev", { n: PAGE_SIZE })}
                onClick={() => {
                  onPage(page - 1);
                }}
              >
                <Icon id="i-chev" className="w-4 h-4 rotate-180" />
              </button>
              <span className="num px-1">{t("report.pageOf", { page, pages })}</span>
              <button
                type="button"
                className="h-8 px-3 rounded-xl bg-dost-soft text-dost-deep flex items-center gap-1 disabled:opacity-50"
                disabled={page >= pages || loading}
                onClick={() => {
                  onPage(page + 1);
                }}
              >
                {t("report.next", { n: PAGE_SIZE })}
                <Icon id="i-chev" className="w-4 h-4" />
              </button>
            </div>
          </nav>
        </>
      )}
      <GuardrailLine className="px-2 pb-1" />
      {notScored ? <p className="pr-2 pl-[30px] text-[11.5px] text-muted font-semibold">{notScored}</p> : null}
    </section>
  );
}
