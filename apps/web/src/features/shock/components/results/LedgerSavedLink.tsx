import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

interface Props {
  /** Ledger rows the pipeline wrote (shown only when above 0). */
  rows: number;
  /** The new version number of the hero forecast. */
  version: number;
}

/** "Saved to the report card as version 2. Version 1 is kept, crossed out, never deleted." → /report-card */
export default function LedgerSavedLink({ rows, version }: Props) {
  const { t } = useLang();
  if (rows <= 0) return null;
  return (
    <Link
      to="/report-card"
      className="flex items-center gap-3 rounded-2xl bg-dost-soft text-dost-deep px-3.5 py-2.5 text-[13.5px] font-bold"
    >
      <Icon id="t-report" className="w-5 h-5 flex-none" />
      <span className="flex-1">{t("shockResult.ledgerSaved", { v: version, prev: Math.max(1, version - 1) })}</span>
      <span className="rounded-full bg-white px-2 py-0.5 text-[12px] num whitespace-nowrap">
        {t("shockResult.ledgerRows", { n: rows })}
      </span>
    </Link>
  );
}
