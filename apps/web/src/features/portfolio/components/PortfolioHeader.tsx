import type { ReactNode } from "react";
import { useLang } from "@/i18n";
import PortfolioTabs from "./PortfolioTabs";

interface Props {
  title: string;
  /** The pill next to the title: the paper-money note, or the LIVE book line on What if. */
  pill: ReactNode;
}

/** Eyebrow, h1, a pill and the shared tabs: the 56px header of both portfolio pages. */
export default function PortfolioHeader({ title, pill }: Props) {
  const { t, lang } = useLang();
  return (
    <header className="flex items-end justify-between gap-4 h-[56px] flex-none">
      <div className="min-w-0">
        <p className={`eyebrow ${lang === "hi" ? "!tracking-normal !text-[13px]" : ""}`}>{t("portfolio.eyebrow")}</p>
        <div className="flex items-center gap-3 mt-0.5 min-w-0">
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight whitespace-nowrap">{title}</h1>
          {pill}
        </div>
      </div>
      <PortfolioTabs />
    </header>
  );
}
