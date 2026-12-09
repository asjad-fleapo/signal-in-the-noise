import type { Ref } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { ReadmeState } from "./readme";

/** Lines visible in the preview box; the rest stay in the box (hidden) so a manual select-all copies the whole block. */
export const PREVIEW_LINES = 4;

interface Props {
  readme: ReadmeState;
  onCopy: () => void;
  onRetry: () => void;
  /** The box the copy fallback selects. */
  ref?: Ref<HTMLDivElement>;
}

/**
 * The README outputs block, first lines only, each cut with an ellipsis and never wrapped (spec 07 §3).
 * The markdown is printed as plain text, never parsed into HTML. */
export default function ReadmePreview({ readme, onCopy, onRetry, ref }: Props) {
  const { t } = useLang();
  const lines = readme.text === null ? [] : readme.text.split("\n").filter((l) => l.trim() !== "");

  return (
    <section className="card p-3" aria-label={t("report.readmeTitle")}>
      <div className="flex items-center justify-between">
        <h2 className="text-[13.5px] font-extrabold">{t("report.readmeTitle")}</h2>
        <button
          type="button"
          className="text-[13px] font-bold text-dost flex items-center gap-1 disabled:opacity-50"
          disabled={readme.status !== "ready"}
          onClick={onCopy}
        >
          <Icon id="i-copy" className="w-4 h-4" />
          {t("report.copy")}
        </button>
      </div>
      <div
        ref={ref}
        data-testid="readme-box"
        className="font-mono mt-1.5 rounded-xl bg-ink text-[#E9E6F5] px-3 py-2 text-[11px] leading-[15px] overflow-hidden"
        style={{ maxHeight: PREVIEW_LINES * 15 + 16 }}
      >
        {readme.status === "loading" ? <p className="text-white/70">{t("report.readmeLoading")}</p> : null}
        {readme.status === "error" ? (
          <p className="text-white/80">
            {t("report.readmeError")}{" "}
            <button type="button" className="underline font-bold text-hl" onClick={onRetry}>
              {t("report.tryAgain")}
            </button>
          </p>
        ) : null}
        {lines.map((line, i) => (
          <p key={i} className={`truncate ${line.startsWith("#") ? "text-hl" : ""}`}>
            {line}
          </p>
        ))}
      </div>
    </section>
  );
}
