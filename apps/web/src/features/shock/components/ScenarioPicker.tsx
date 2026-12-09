import { Icon } from "@/components/ui/Sprite";
import { type StringKey, useLang } from "@/i18n";
import { PRESETS, type PresetKey } from "./constants";

/** Name and hint of each sample, by what it is, never by an expected market move (spec 10 §8). */
const PRESET_WORDS: Record<PresetKey, { name: StringKey; hint: StringKey }> = {
  rate_hike: { name: "shock.presetRateHike", hint: "shock.presetRateHikeHint" },
  fake_fraud: { name: "shock.presetFakeFraud", hint: "shock.presetFakeFraudHint" },
  trick_pdf: { name: "shock.presetTrickPdf", hint: "shock.presetTrickPdfHint" },
};

interface Props {
  value: PresetKey | null;
  onChange: (key: PresetKey) => void;
  disabled?: boolean;
}

/** The three judge scenarios as toggle buttons: icon, name, hint and a radio mark. */
export default function ScenarioPicker({ value, onChange, disabled = false }: Props) {
  const { t } = useLang();
  return (
    <div className="flex flex-col gap-2" role="group" aria-label={t("shock.presetsAria")}>
      {PRESETS.map((p, i) => {
        const on = value === p.key;
        return (
          <button
            key={p.key}
            type="button"
            aria-pressed={on}
            aria-keyshortcuts={String(i + 1)}
            disabled={disabled}
            onClick={() => {
              onChange(p.key);
            }}
            className={`h-[72px] px-3.5 rounded-[20px] bg-white flex items-center gap-3 text-left disabled:opacity-60 ${
              on ? "border-2 border-dost shadow-[0_0_0_4px_var(--color-dost-soft)]" : "border border-line"
            }`}
          >
            <span className={`w-11 h-11 rounded-2xl grid place-items-center flex-none ${p.tone}`}>
              <Icon id={p.icon} className="w-5 h-5" />
            </span>
            <span className="min-w-0">
              <span className="block text-[17px] font-extrabold leading-tight">{t(PRESET_WORDS[p.key].name)}</span>
              <span className="block text-[13px] text-muted font-semibold">{t(PRESET_WORDS[p.key].hint)}</span>
            </span>
            {on ? (
              <span className="ml-auto w-7 h-7 rounded-full bg-dost text-white grid place-items-center flex-none">
                <Icon id="i-check" className="w-4 h-4" />
              </span>
            ) : (
              <span className="ml-auto w-7 h-7 rounded-full border-2 border-[#C9C3DB] flex-none" />
            )}
          </button>
        );
      })}
    </div>
  );
}
