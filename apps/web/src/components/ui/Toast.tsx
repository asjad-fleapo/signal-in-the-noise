import { useEffect } from "react";
import { useLang } from "@/i18n";
import { Icon } from "./Sprite";

/** How long a toast stays before it hides by itself (spec 00). */
export const TOAST_MS = 4_000;

export interface ToastAction {
  label: string;
  onClick: () => void;
}

interface Props {
  message: string;
  /** `error` adds the warning icon; the words carry the meaning either way. */
  tone?: "info" | "error";
  /** Optional button, for example "Try again" after a failed POST (spec 20, Logic 7). */
  action?: ToastAction;
  /** Called after `TOAST_MS`, on Dismiss and after the action runs. The parent removes the toast. */
  onDismiss: () => void;
}

/**
 * A one-off message for a button press that failed or needs a note ("A run is already going. Showing it.").
 * Bottom centre, polite live region, and it never takes focus, so keyboard users stay where they were.
 * Render it only while there is a message: `{toast && <Toast {...toast} onDismiss={() => setToast(null)} />}`.
 */
export default function Toast({ message, tone = "info", action, onDismiss }: Props) {
  const { t } = useLang();

  useEffect(() => {
    const id = setTimeout(onDismiss, TOAST_MS);
    return () => {
      clearTimeout(id);
    };
  }, [message, onDismiss]);

  return (
    <div className="fixed bottom-14 left-1/2 -translate-x-1/2 z-50" role="status" aria-live="polite">
      <div className="toast">
        {tone === "error" ? <Icon id="i-warn" className="w-4 h-4 text-bear" /> : null}
        <span>{message}</span>
        {action ? (
          <button
            type="button"
            className="font-extrabold underline underline-offset-2"
            onClick={() => {
              action.onClick();
              onDismiss();
            }}
          >
            {action.label}
          </button>
        ) : null}
        <button
          type="button"
          className="opacity-80 hover:opacity-100"
          aria-label={t("state.dismiss")}
          onClick={onDismiss}
        >
          <Icon id="i-x" className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
