import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import { Icon } from "./Sprite";

interface Props {
  /** Receipt id, "S1": shown only in the drawer header and the accessible name (spec 00, Logic 6). */
  label: string;
  /** What the user sees: "Q2 results, p.4". */
  chip: string;
  /** Added by a shock. */
  isNew?: boolean;
  /** Its drawer is open. */
  active?: boolean;
  size?: "md" | "lg";
  onOpen: (label: string) => void;
}

/** A citation you can open: a button that asks its screen to show the receipt drawer. */
export default function ReceiptChip({ label, chip, isNew = false, active = false, size = "md", onOpen }: Props) {
  const { lang } = useLang();
  const cls = ["rc", size === "lg" && "lg", active && "on", isNew && "new"].filter(Boolean).join(" ");
  return (
    <button
      type="button"
      className={cls}
      aria-label={kit("receiptAria", lang, { label, chip })}
      aria-haspopup="dialog"
      aria-expanded={active}
      onClick={() => onOpen(label)}
    >
      <span className="rc-i">
        <Icon id="i-doc" />
      </span>
      <span className="rc-t">{chip}</span>
    </button>
  );
}
