import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { safeHidden, techniqueKey } from "./resultModel";

interface Props {
  fileName: string | null;
  /** Page of the hit, or null for pasted text or a link. */
  page: number | null;
  pages: number | null;
  /** Visible text on the same page (already cleaned by the server), if extracted. */
  visibleText: string | null;
  hiddenText: string;
  technique: string;
}

/**
 * A mock of the page with the hidden line revealed as evidence. The line is a React text node inside `<q>`:
 * never HTML, never a link, never an attribute, cut to 200 characters. Nothing here is focusable or
 * selectable by default, so nobody copies the instruction by accident.
 */
export default function HiddenTextReveal({ fileName, page, pages, visibleText, hiddenText, technique }: Props) {
  const { t } = useLang();
  const tech = techniqueKey(technique);
  const label =
    page !== null
      ? tech
        ? t("shockResult.boxLabel", { technique: t(tech), page })
        : t("shockResult.boxLabelPage", { page })
      : tech
        ? t("shockResult.boxLabelNoPage", { technique: t(tech) })
        : t("shockResult.boxLabelBare");
  const caption =
    page === null
      ? t("shockResult.captionPasted")
      : pages !== null
        ? t("shockResult.caption", { page, pages })
        : t("shockResult.captionNoPages", { page });
  const file = fileName ?? "";
  return (
    <figure
      className="rounded-[20px] bg-[#E9E6EF] p-3 select-none"
      aria-label={
        page !== null ? t("shockResult.figureAria", { page, file }) : t("shockResult.figureAriaNoPage", { file })
      }
    >
      <figcaption className="flex justify-between gap-3 text-[12.5px] font-bold text-wait-deep">
        <span className="truncate">{file}</span>
        <span className="whitespace-nowrap">{caption}</span>
      </figcaption>
      <div className="mt-2 rounded-xl bg-white px-4 py-3 shadow-sm">
        {visibleText ? (
          <p className="text-[13px] text-muted font-medium leading-snug line-clamp-2" lang="en">
            {visibleText}
          </p>
        ) : (
          <div className="flex flex-col gap-1.5" aria-hidden="true">
            <span className="h-2.5 w-full rounded bg-mist" />
            <span className="h-2.5 w-3/4 rounded bg-mist" />
          </div>
        )}
        <div className="mt-2.5 rounded-xl border-2 border-dashed border-skep bg-skep-soft p-2.5">
          <p className="text-[12.5px] font-extrabold text-skep-deep flex items-center gap-1.5">
            <Icon id="i-eyeoff" className="w-4 h-4" />
            {label}
          </p>
          <p className="mt-1.5 rounded-md bg-white px-2.5 py-1.5 font-mono text-[16px] font-bold leading-snug line-clamp-3 break-words">
            <q lang="en" dir="auto">
              {safeHidden(hiddenText)}
            </q>
          </p>
        </div>
      </div>
    </figure>
  );
}
