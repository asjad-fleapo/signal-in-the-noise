import { useEffect } from "react";
import { Link, useParams } from "react-router";
import { useLang, type StringKey } from "../i18n";
import { setLastTicker } from "../lib/lastTicker";

interface Props {
  title: StringKey;
  frame: string;  // design/dost/screens/<frame>.html
  phase: number;  // build-order row in design/dost/README.md
}

/** Stand-in for a Dost screen until its phase is built. Lives inside AppShell, so the shell is real. */
export default function ScreenPlaceholder({ title, frame, phase }: Props) {
  const { t } = useLang();
  const params = useParams();

  useEffect(() => {
    if (params.ticker) setLastTicker(params.ticker);
  }, [params.ticker]);

  const detail = Object.values(params).filter(Boolean).join(" · ");

  return (
    <div className="h-full flex flex-col">
      <p className="eyebrow">{detail || `Frame ${frame}`}</p>
      <h1 className="text-[26px] font-extrabold tracking-tight leading-tight">{t(title)}</h1>
      <div className="mt-6 rounded-[20px] border border-dashed border-line bg-white/60 p-6 max-w-[560px]">
        <p className="text-[14px] text-muted font-medium">{t("page.soon")}</p>
        <p className="mt-2 text-[12px] text-muted num">
          design/dost/screens/{frame}.html · build phase {phase}
        </p>
        <Link to="/" className="btn-sec inline-flex mt-4 h-9 px-3.5 !rounded-xl text-[13px] items-center">
          {t("page.goHome")}
        </Link>
      </div>
    </div>
  );
}
