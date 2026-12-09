import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";

/** The append-only rule in plain words (spec 07 §3.2): static, so it renders before any data arrives. */
export default function AppendOnlyBanner() {
  const { t } = useLang();
  return (
    <div className="mt-2.5 min-h-[54px] rounded-2xl bg-ink text-white px-4 py-2 flex items-center gap-3">
      <span className="w-8 h-8 rounded-full bg-white/15 grid place-items-center flex-none text-hl" aria-hidden="true">
        <Icon id="i-lock" className="w-[18px] h-[18px]" />
      </span>
      <p className="text-[13px] leading-[1.4] text-white/80">
        <b className="text-white text-[14.5px] font-extrabold">{t("report.bannerLead")}</b> {t("report.bannerBody")}
      </p>
    </div>
  );
}
