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
  children: ReactNode;
}

/**
 * Centred dialog in the shell's #overlay: focus trapped, Esc / scrim / close button close it and focus
 * returns to the opener. Stops above the footer so the guardrail stays visible.
 */
export default function Modal({ open, onClose, title, children }: Props) {
  const { lang } = useLang();
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusTrap(panel, open, onClose);
  if (!open) return null;

  return createPortal(
    <div className="fixed inset-x-0 top-0 bottom-(--spacing-foot) z-50 grid place-items-center p-6">
      <button type="button" className="scrim" tabIndex={-1} aria-hidden="true" onClick={onClose} />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative card w-[520px] max-w-full max-h-full overflow-y-auto p-6 shadow-pop"
      >
        <div className="flex items-start gap-3">
          <h2 id={titleId} className="flex-1 min-w-0 font-extrabold text-[20px] pt-2">
            {title}
          </h2>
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
