import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Sprite";
import Toast from "@/components/ui/Toast";
import { useLang } from "@/i18n";
import type { Lang } from "@/types";
import { useResultKeys } from "./hooks";

/** How long the button reads "Copied" (spec 13 §6). */
export const COPIED_MS = 2_000;

/** Select the reply's text so the user can copy it by hand when the clipboard is blocked. */
function selectText(el: HTMLElement | null): void {
  const sel = window.getSelection();
  if (!el || !sel) return;
  const range = document.createRange();
  range.selectNodeContents(el);
  sel.removeAllRanges();
  sel.addRange(range);
}

/**
 * A kind reply for the group that sent the fake, in the reader's language. Copy writes it to the clipboard
 * as plain text (`C` does the same); if the clipboard is blocked the text is selected instead.
 */
export default function PoliteReply({ text }: { text: Record<Lang, string> }) {
  const { t, lang } = useLang();
  const message = text[lang];
  const bubble = useRef<HTMLParagraphElement>(null);
  const [copied, setCopied] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const dismiss = useCallback(() => {
    setToast(null);
  }, []);

  useEffect(() => {
    if (!copied) return;
    const id = setTimeout(() => {
      setCopied(false);
    }, COPIED_MS);
    return () => {
      clearTimeout(id);
    };
  }, [copied]);

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(message);
      setCopied(true);
      setToast(t("shockResult.toastCopied"));
    } catch {
      selectText(bubble.current);
      setToast(t("shockResult.toastBlocked"));
    }
  }, [message, t]);

  useResultKeys({ c: () => void copy() });

  return (
    <section className="card !rounded-[20px] p-3.5" aria-labelledby="shock-reply">
      <div className="flex items-center justify-between gap-3">
        <h3 id="shock-reply" className="text-[14px] font-extrabold">
          {t("shockResult.replyTitle")} <span className="font-semibold text-muted">· {t("shockResult.replyHint")}</span>
        </h3>
        <button
          type="button"
          className="btn-sec h-9 px-3 text-[14px] flex items-center gap-1.5 flex-none"
          onClick={() => void copy()}
          aria-keyshortcuts="C"
        >
          <Icon id={copied ? "i-check" : "i-copy"} className="w-4 h-4" />
          {copied ? t("shockResult.copied") : t("shockResult.copy")}
        </button>
      </div>
      <p
        ref={bubble}
        lang={lang}
        className="mt-2 rounded-[16px] rounded-tl-sm bg-bull-soft px-3 py-2 text-[14px] font-medium leading-snug"
      >
        {message}
      </p>
      <span className="sr-only" aria-live="polite">
        {copied ? t("shockResult.copied") : ""}
      </span>
      {toast && <Toast message={toast} onDismiss={dismiss} />}
    </section>
  );
}
