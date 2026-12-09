import Skeleton from "@/components/ui/Skeleton";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { LedgerSummary as Summary } from "@/types";

interface Props {
  /** The API summary; null before any run (tiles read 0 and "n/a"). */
  summary: Summary | null;
  loading: boolean;
}

interface Tile {
  key: string;
  value: string;
  label: string;
  tone?: "dost" | "coral";
}

/** "2027-01-06" → { day: "6 Jan", year: "2027" } in the screen language. */
function splitDate(date: string, lang: "en" | "hi"): { day: string; year: string } {
  const parts = dateLong(date, lang).split(" ");
  return { day: parts.slice(0, -1).join(" "), year: parts[parts.length - 1] };
}

/** Five tiles over the ledger (spec 07 §3.1). Every number comes from `GET /api/ledger/summary`, never the client. */
export default function LedgerSummary({ summary, loading }: Props) {
  const { t, lang } = useLang();
  const next = summary ? splitDate(summary.next_resolution, lang) : null;
  const revised = summary?.revised ?? 0;
  const tiles: Tile[] = [
    { key: "open", value: String(summary?.open ?? 0), label: t("report.open"), tone: "dost" },
    { key: "resolved", value: String(summary?.resolved ?? 0), label: t("report.resolved") },
    {
      key: "average",
      value: summary ? summary.avg_p_yes.toFixed(1) : t("report.none"),
      label: t("report.average"),
    },
    {
      key: "next",
      value: next ? next.day : t("report.none"),
      label: next ? t("report.nextResult", { year: next.year }) : t("report.nextResultNone"),
    },
    { key: "revised", value: String(revised), label: t("report.revised"), tone: revised > 0 ? "coral" : undefined },
  ];

  return (
    <ul className="grid grid-cols-5 gap-2.5 h-[72px]" aria-label={t("report.summaryAria")}>
      {tiles.map((tile) => (
        <li
          key={tile.key}
          data-testid={`tile-${tile.key}`}
          className={`card !rounded-2xl px-3.5 flex flex-col justify-center ${
            tile.tone === "coral" ? "!bg-coral-soft !border-[#FFD9CB]" : ""
          }`}
        >
          {loading ? (
            <Skeleton w={56} h={28} decorative />
          ) : (
            <p
              className={`text-[28px] font-extrabold num leading-none ${
                tile.tone === "dost" ? "text-dost" : tile.tone === "coral" ? "text-coral-deep" : ""
              }`}
            >
              {tile.value}
            </p>
          )}
          <p
            className={`mt-1.5 text-[12.5px] font-bold leading-none truncate ${
              tile.tone === "coral" ? "text-coral-deep" : "text-muted"
            }`}
          >
            {tile.label}
          </p>
        </li>
      ))}
    </ul>
  );
}
