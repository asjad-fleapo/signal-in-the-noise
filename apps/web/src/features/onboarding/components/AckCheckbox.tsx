import { Icon } from "@/components/ui/Sprite";

interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
}

/**
 * The acknowledgement: a real checkbox (click, Space and screen readers work natively) drawn as a 28 px box
 * in a 68 px row. Never pre-ticked (spec 01 §8).
 */
export default function AckCheckbox({ checked, onChange, label }: Props) {
  return (
    <label className="flex-1 flex items-center gap-3 rounded-2xl border-2 border-dost bg-white px-4 min-h-[68px] cursor-pointer has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-dost">
      <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span
        aria-hidden="true"
        className={
          "w-7 h-7 rounded-lg grid place-items-center flex-none border-2 border-dost " +
          (checked ? "bg-dost text-white" : "bg-white")
        }
      >
        {checked ? <Icon id="i-check" className="w-4 h-4" /> : null}
      </span>
      <span className="text-[15px] font-bold leading-snug">{label}</span>
    </label>
  );
}
