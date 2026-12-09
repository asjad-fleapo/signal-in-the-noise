import { useId } from "react";
import { Icon } from "@/components/ui/Sprite";
import type { Lang } from "@/types";

interface Props {
  value: Lang;
  onChange: (lang: Lang) => void;
  label: string;
  /** Button text per language, each in its own script. */
  names: Record<Lang, string>;
}

const LANGS: Lang[] = ["en", "hi"];

/** Two pressed/unpressed buttons; the pressed one also shows a check, so state is not colour alone. */
export default function LangPicker({ value, onChange, label, names }: Props) {
  const labelId = useId();
  return (
    <div className="flex-none">
      <p id={labelId} className="text-[12px] font-extrabold tracking-[.06em] uppercase text-muted">
        {label}
      </p>
      <div className="seg mt-1.5" role="group" aria-labelledby={labelId}>
        {LANGS.map((l) => (
          <button
            key={l}
            type="button"
            lang={l}
            aria-pressed={value === l}
            className={"min-h-11 !px-5 !text-[15px] flex items-center gap-1.5" + (l === "hi" ? " deva" : "")}
            onClick={() => onChange(l)}
          >
            {value === l ? <Icon id="i-check" className="w-4 h-4 text-bull-deep" /> : null}
            {names[l]}
          </button>
        ))}
      </div>
    </div>
  );
}
