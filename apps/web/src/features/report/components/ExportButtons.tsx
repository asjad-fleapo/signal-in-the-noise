import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { EXPORTS } from "./readme";

interface Props {
  /** Copy the full README block; disabled until it has loaded. */
  onCopy: () => void;
  canCopy: boolean;
}

/**
 * The two CSV downloads and "Copy README block" (spec 07 §3, §7). Downloads are plain `<a href download>` links
 * to the API origin, so they work without JavaScript and the user stays on the page.
 */
export default function ExportButtons({ onCopy, canCopy }: Props) {
  const { t } = useLang();
  return (
    <div className="flex items-center gap-2 flex-none" role="group" aria-label={t("report.exportsAria")}>
      {EXPORTS.map((e) => (
        <a
          key={e.file}
          href={e.href}
          download={e.file}
          aria-label={t("report.downloadAria", { file: e.file })}
          className="btn-sec h-10 px-3.5 text-[14px] flex items-center gap-2"
        >
          <Icon id="i-download" className="w-4 h-4 text-dost" />
          {e.file}
        </a>
      ))}
      <button
        type="button"
        className="btn-pri h-10 px-4 text-[14px] flex items-center gap-2"
        disabled={!canCopy}
        onClick={onCopy}
      >
        <Icon id="i-copy" className="w-4 h-4" />
        {t("report.copyReadme")}
      </button>
    </div>
  );
}
