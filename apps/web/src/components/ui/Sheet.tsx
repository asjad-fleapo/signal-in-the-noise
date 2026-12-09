import { useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import { overlayRoot, useFocusTrap } from "@/lib/focusTrap";
import { Icon } from "./Sprite";

interface Props {
  open: boolean;
  onClose: () => void;
  title: string;
  /** Small eyebrow above the title ("RECEIPT · S1"). */
  kicker?: string;
  /** Right drawer (desktop) or bottom sheet. */
  side?: "right" | "bottom";
  children: ReactNode;
}

const PANEL = {
  right: "right-0 top-0 bottom-0 w-[480px] max-w-full rounded-l-(--radius-sheet) p-6",
  bottom: "left-4 right-4 bottom-0 max-h-[85%] rounded-t-(--radius-sheet) p-5 pt-2.5",
} as const;

/**
 * Drawer / bottom sheet in the shell's #overlay. Traps focus, closes on Esc, the scrim or the close
 * button, and gives focus back to the opener. Stops above the footer so the guardrail stays visible.
 */
export default function Sheet({ open, onClose, title, kicker, side = "right", children }: Props) {
  const { lang } = useLang();
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusTrap(panel, open, onClose);
  if (!open) return null;

  return createPortal(
    <div className="fixed inset-x-0 top-0 bottom-(--spacing-foot) z-50">
      <button type="button" className="scrim" tabIndex={-1} aria-hidden="true" onClick={onClose} />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`absolute flex flex-col bg-white overflow-y-auto shadow-sheet ${PANEL[side]}`}
      >
        {side === "bottom" && <div className="grab" aria-hidden="true" />}
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            {kicker && <p className="text-[11px] font-extrabold tracking-[.1em] text-dost-deep uppercase">{kicker}</p>}
            <h2 id={titleId} className="font-extrabold text-[18px] mt-0.5">
              {title}
            </h2>
          </div>
          <button
            type="button"
            className="btn-ghost size-11 grid place-items-center flex-none"
            aria-label={kit("close", lang)}
            onClick={onClose}
          >
            <Icon id="i-x" className="w-5 h-5" />
          </button>
        </div>
        <div className="mt-3">{children}</div>
      </div>
    </div>,
    overlayRoot(),
  );
}
