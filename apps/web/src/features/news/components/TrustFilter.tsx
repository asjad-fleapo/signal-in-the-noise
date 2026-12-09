import { Icon } from "@/components/ui/Sprite";
import { type StringKey, useLang } from "@/i18n";
import { TRUST_LABELS } from "@/i18n/labels";
import type { Trust } from "@/types";
import { TRUST_ORDER, type TrustFilterValue } from "./feed";

const WORDS: Record<TrustFilterValue, StringKey> = {
  all: "news.filterAll",
  verified: "news.filterVerified",
  unverified: "news.filterUnverified",
  rejected: "news.filterRejected",
  injection: "news.filterInjection",
};

interface Props {
  /** Per-trust counts, or null while loading (then each count shows "…"). */
  counts: Record<Trust, number> | null;
  value: TrustFilterValue;
  onChange: (value: TrustFilterValue) => void;
}

/** Five `aria-pressed` pills, each with its badge icon, its words and its count (spec 08 §3.2). */
export default function TrustFilter({ counts, value, onChange }: Props) {
  const { t } = useLang();
  const total = counts ? TRUST_ORDER.reduce((sum, k) => sum + counts[k], 0) : null;
  const options: TrustFilterValue[] = ["all", ...TRUST_ORDER];

  return (
    <div className="flex items-center gap-2 h-9 flex-none">
      <div className="flex gap-2" role="group" aria-label={t("news.filtersAria")}>
        {options.map((key) => {
          const n = key === "all" ? total : (counts?.[key] ?? null);
          const label = t(WORDS[key]);
          const pressed = value === key;
          return (
            <button
              key={key}
              type="button"
              aria-pressed={pressed}
              aria-label={n === null ? label : t("news.filterCount", { label, n })}
              onClick={() => {
                onChange(key);
              }}
              className={`h-9 px-3.5 rounded-full border text-[13.5px] font-bold flex items-center gap-1.5 ${
                pressed ? "bg-ink text-white border-ink" : "bg-white border-line"
              }`}
            >
              {key !== "all" && <Icon id={TRUST_LABELS[key].icon} className="w-4 h-4" />}
              {label}
              <span className="num opacity-80">{n ?? "…"}</span>
            </button>
          );
        })}
      </div>
      {counts && (
        <p className="ml-auto text-[13px] font-semibold text-muted flex items-center gap-1.5">
          <Icon id="i-lock" className="w-3.5 h-3.5" />
          {t("news.keptOut", { fake: counts.rejected, trick: counts.injection, wait: counts.unverified })}
        </p>
      )}
    </div>
  );
}
