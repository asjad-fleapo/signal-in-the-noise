import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

/** "Explain it simply", "हिंदी में समझिए" (switches the language) and "Listen" (spec 04 §2). */
export default function ExplainLinks({ ticker }: { ticker: string }) {
  const { t, setLang } = useLang();
  const to = `/explain/${encodeURIComponent(ticker)}`;
  const cls = "h-11 rounded-btn bg-dost-soft text-dost-deep flex items-center justify-center gap-2";
  return (
    <nav className="grid grid-cols-3 gap-3 text-[14px] font-bold" aria-label={t("research.explainSimple")}>
      <Link to={to} className={cls}>
        <Icon id="i-sparkle" className="w-4 h-4" />
        {t("research.explainSimple")}
      </Link>
      <Link to={to} className={`${cls} deva`} lang="hi" onClick={() => setLang("hi")}>
        {t("research.explainHindi")}
      </Link>
      <Link to={`${to}?listen=1`} className={cls}>
        <Icon id="i-speaker" className="w-4 h-4" />
        {t("research.listen")}
      </Link>
    </nav>
  );
}
