import { Icon } from "@/components/ui/Sprite";

export interface GuardrailItem {
  icon: string;
  bold: string;
  rest?: string;
}

/** The four guardrail statements (guardrails.md §3, Onboarding row) in a 2×2 grid. */
export default function GuardrailList({ items }: { items: GuardrailItem[] }) {
  return (
    <ul className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2.5 text-[14.5px] font-semibold leading-snug">
      {items.map((it) => (
        <li key={it.bold} className="flex gap-2.5">
          <Icon id={it.icon} className="w-5 h-5 flex-none text-dost" />
          <span>
            <b className="font-extrabold">{it.bold}</b>
            {it.rest ? ` ${it.rest}` : null}
          </span>
        </li>
      ))}
    </ul>
  );
}
