import { useLang } from "@/i18n";

interface Props {
  label: string;
  /** The highlight in focus: a solid tag (the others are outlined), a shape difference as well as colour. */
  focused: boolean;
  onSelect: () => void;
}

/** The receipt label ("S1") in the paper's left margin; pressing it moves the focus to that highlight. */
export default function MarginTag({ label, focused, onSelect }: Props) {
  const { t } = useLang();
  return (
    <button
      type="button"
      className={focused ? "tag" : "tag dim"}
      aria-label={t("sources.receiptAria", { label })}
      aria-pressed={focused}
      onClick={onSelect}
    >
      {label}
    </button>
  );
}
