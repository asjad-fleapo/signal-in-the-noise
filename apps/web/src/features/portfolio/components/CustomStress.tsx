import { useId, useState, type ReactNode } from "react";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import {
  BOUNDS,
  type CustomInputs,
  SECTORS,
  ZERO_INPUTS,
  allZero,
  clampInput,
  customRequest,
  type StressRequest,
} from "./stressModel";

interface Props {
  /** A run is in flight: the button says "Running…" and the sliders lock. */
  busy: boolean;
  /** The presets have not loaded, the API failed, or the app is offline. */
  disabled: boolean;
  /** Inline message under the row after a failed run. */
  error: string | null;
  onRun: (body: StressRequest) => void;
}

type SliderKey = keyof typeof BOUNDS;
const MINUS = "−";

function signed(n: number, unit: string): string {
  if (n === 0) return `0${unit}`;
  return `${n < 0 ? MINUS : "+"}${String(Math.abs(n))}${unit}`;
}

/**
 * Build your own what-if (spec 16 §3.4): four native range inputs bounded inside the API's own validation and a
 * primary button that POSTs the non-zero shocks. All-zero inputs disable the button.
 */
export default function CustomStress({ busy, disabled, error, onRun }: Props) {
  const { t } = useLang();
  const [v, setV] = useState<CustomInputs>(ZERO_INPUTS);
  const hintId = useId();
  const set = (key: SliderKey, value: number) => {
    setV((old) => ({ ...old, [key]: clampInput(key, value) }));
  };
  const zero = allZero(v);
  const locked = busy || disabled;
  const valueText = (n: number, bps = false) => {
    const abs = Math.abs(n);
    if (bps) return t(n < 0 ? "portfolio.vtMinusBps" : "portfolio.vtBps", { n: abs });
    return t(n < 0 ? "portfolio.vtMinusPercent" : "portfolio.vtPercent", { n: abs });
  };
  return (
    <section className="card px-[18px] py-3 h-[110px] flex-none flex flex-col" aria-label={t("portfolio.customTitle")}>
      <div className="flex items-center gap-3 h-[24px] min-w-0">
        <h2 className="text-[15px] font-extrabold whitespace-nowrap">{t("portfolio.customTitle")}</h2>
        <p className="text-[12.5px] font-semibold text-muted truncate">
          {error ? (
            <span className="text-bear-deep font-bold" role="alert">
              {error}
            </span>
          ) : (
            t("portfolio.customHelp")
          )}
        </p>
      </div>
      <div className="grid grid-cols-[1fr_1fr_1fr_1.25fr_176px] gap-5 items-end mt-auto">
        <Slider
          name="nifty"
          label={t("portfolio.sNifty")}
          value={v.nifty}
          shown={signed(v.nifty, "%")}
          valueText={valueText(v.nifty)}
          ends={[signed(BOUNDS.nifty.min, "%"), signed(BOUNDS.nifty.max, "%")]}
          locked={locked}
          onChange={set}
        />
        <Slider
          name="repo"
          label={t("portfolio.sRepo")}
          value={v.repo}
          shown={signed(v.repo, " bps")}
          valueText={valueText(v.repo, true)}
          ends={[signed(BOUNDS.repo.min, ""), signed(BOUNDS.repo.max, " bps")]}
          locked={locked}
          onChange={set}
        />
        <Slider
          name="rupee"
          label={t("portfolio.sRupee")}
          value={v.rupee}
          shown={signed(v.rupee, "%")}
          valueText={valueText(v.rupee)}
          ends={[
            `${signed(BOUNDS.rupee.min, "%")} ${t("portfolio.weaker")}`,
            `${signed(BOUNDS.rupee.max, "%")} ${t("portfolio.stronger")}`,
          ]}
          locked={locked}
          onChange={set}
        />
        <Slider
          name="sectorMove"
          label={t("portfolio.sSector")}
          value={v.sectorMove}
          shown={signed(v.sectorMove, "%")}
          valueText={valueText(v.sectorMove)}
          ends={[signed(BOUNDS.sectorMove.min, "%"), signed(BOUNDS.sectorMove.max, "%")]}
          locked={locked}
          onChange={set}
          extra={
            <select
              aria-label={t("portfolio.sectorPick")}
              className="h-[24px] px-1.5 rounded-lg border border-line bg-white text-[13px] font-bold"
              value={v.sector}
              disabled={locked}
              onChange={(e) => {
                setV((old) => ({ ...old, sector: e.target.value }));
              }}
            >
              {SECTORS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          }
        />
        <div className="self-center">
          <button
            type="button"
            className="btn-pri w-full h-[52px] text-[16px] flex items-center justify-center gap-2"
            disabled={locked || zero}
            aria-busy={busy || undefined}
            aria-describedby={zero ? hintId : undefined}
            onClick={() => {
              onRun(customRequest(v));
            }}
          >
            <Icon id={busy ? "i-hourglass" : "i-play"} className="w-4 h-4" />
            {busy ? t("portfolio.running") : t("portfolio.run")}
          </button>
          <span id={hintId} className="sr-only">
            {t("portfolio.zeroHint")}
          </span>
        </div>
      </div>
    </section>
  );
}

interface SliderProps {
  name: SliderKey;
  label: string;
  value: number;
  shown: string;
  valueText: string;
  ends: [string, string];
  locked: boolean;
  onChange: (key: SliderKey, value: number) => void;
  extra?: ReactNode;
}

function Slider({ name, label, value, shown, valueText, ends, locked, onChange, extra }: SliderProps) {
  const id = useId();
  const b = BOUNDS[name];
  return (
    <div className="min-w-0">
      <div className="flex justify-between items-center gap-2 text-[13px] font-bold">
        <span className="flex items-center gap-1.5 min-w-0">
          <label htmlFor={id} className="truncate">
            {label}
          </label>
          {extra}
        </span>
        <b className="num text-[15px] whitespace-nowrap" aria-hidden="true">
          {shown}
        </b>
      </div>
      <input
        id={id}
        type="range"
        min={b.min}
        max={b.max}
        step={b.step}
        value={value}
        disabled={locked}
        aria-valuetext={valueText}
        className="w-full mt-1.5 accent-[#4F46E5]"
        onChange={(e) => {
          onChange(name, Number(e.target.value));
        }}
      />
      <div className="flex justify-between text-[11.5px] font-semibold text-muted num" aria-hidden="true">
        <span>{ends[0]}</span>
        <span>{ends[1]}</span>
      </div>
    </div>
  );
}
