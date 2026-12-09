import type { Ref } from "react";
import { Link } from "react-router";
import { useLang } from "@/i18n";

interface Props {
  /** The `R` shortcut focuses this link. */
  reportRef: Ref<HTMLAnchorElement>;
}

/** Column 1 foot: report card (primary), try another, open in News check. No override, no undo (spec 12 §5). */
export default function ResultActions({ reportRef }: Props) {
  const { t } = useLang();
  return (
    <div className="mt-auto flex flex-col gap-2 flex-none">
      <Link ref={reportRef} to="/report-card" className="btn-pri h-12 text-[16px] flex items-center justify-center">
        {t("shockResult.seeReport")}
      </Link>
      <Link to="/shock" className="btn-sec h-11 text-[15px] flex items-center justify-center">
        {t("shockResult.tryAnother")}
      </Link>
      <Link to="/news" className="text-[13.5px] font-bold text-dost-deep underline underline-offset-2 text-center">
        {t("shockResult.openNews")}
      </Link>
      <p className="text-[12px] font-semibold text-muted text-center">{t("shockResult.keysHint")}</p>
    </div>
  );
}
