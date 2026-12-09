import { useEffect, useId, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import Modal from "@/components/ui/Modal";
import { Icon } from "@/components/ui/Sprite";
import { SHOCK_ID_RE } from "@/features/shock/components/constants";
import { type ShockDraft, draftError, emptyDraft, toFormData } from "@/features/shock/components/draft";
import ShockForm from "@/features/shock/components/ShockForm";
import { useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import { apiPostForm, toApiError } from "@/lib/api";
import { runningShockId } from "./feed";

/** Longest claimed source sent; the server repeats its own limit. */
export const MAX_SOURCE_CHARS = 300;

type Notice = { kind: "busy"; id: string | null } | { kind: "error"; text: string } | null;

interface Props {
  open: boolean;
  onClose: () => void;
}

/**
 * Frame 09: paste text, give a link or attach a PDF, and start the same check & re-think as Market Shock.
 * Nothing typed here is trusted or shown as checked; the PDF is sent as bytes and never read in the browser.
 */
export default function AddItemModal({ open, onClose }: Props) {
  const { t } = useLang();
  const navigate = useNavigate();
  const { offline } = useAppStateContext();
  const messageId = useId();
  const sourceId = useId();
  const [draft, setDraft] = useState<ShockDraft>(() => emptyDraft());
  const [source, setSource] = useState("");
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const inFlight = useRef(false);
  const formRef = useRef<HTMLDivElement>(null);

  const error = draftError(draft);
  const canSend = !sending && !offline && error === null;

  // Focus starts in the text box, after the dialog's own trap has focused its first control.
  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(() => formRef.current?.querySelector<HTMLElement>("textarea, input")?.focus(), 0);
    return () => {
      clearTimeout(timer);
    };
  }, [open]);

  const submit = async () => {
    if (!canSend || inFlight.current) return; // a second click or Ctrl+Enter never sends twice
    inFlight.current = true;
    setSending(true);
    setNotice(null);
    const form = toFormData({ ...draft, source: null }, null);
    const claimed = source.trim();
    if (claimed) form.set("claimed_source", claimed);
    try {
      const res = await apiPostForm<{ shock_id: string; feed_id: string }>("/api/shock", form);
      if (!SHOCK_ID_RE.test(res.shock_id)) throw new Error("bad shock id");
      void navigate(`/shock/${res.shock_id}`, { state: { startedAt: Date.now() } });
    } catch (e) {
      const err = toApiError(e);
      if (err.code === "shock_in_progress") setNotice({ kind: "busy", id: await runningShockId() });
      else if (err.code === "file_too_large") setNotice({ kind: "error", text: t("shock.errSize") });
      else if (err.code === "unsupported_file" || err.code === "file_type")
        setNotice({ kind: "error", text: t("shock.errType") });
      else setNotice({ kind: "error", text: t("news.sendFailed") });
      setSending(false);
    } finally {
      inFlight.current = false;
    }
  };

  // Ctrl/Cmd + Enter submits from any field (spec 09 §7); the latest `submit` is read through a ref.
  const submitRef = useRef(submit);
  useEffect(() => {
    submitRef.current = submit;
  });
  useEffect(() => {
    const root = formRef.current;
    if (!open || !root) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        void submitRef.current();
      }
    };
    root.addEventListener("keydown", onKey);
    return () => {
      root.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <Modal open={open} onClose={onClose} title={t("news.modalTitle")}>
      <div ref={formRef} className="flex flex-col gap-3">
        <p className="-mt-2 text-[14px] font-semibold text-muted">{t("news.modalHelper")}</p>
        <ShockForm
          draft={draft}
          error={error}
          messageId={messageId}
          disabled={sending}
          variant="modal"
          onChange={(d) => {
            setDraft(d);
            setNotice(null);
          }}
        />
        <div>
          <label htmlFor={sourceId} className="text-[13.5px] font-extrabold text-muted">
            {t("news.sourceLabel")}
          </label>
          <input
            id={sourceId}
            type="text"
            value={source}
            disabled={sending}
            maxLength={MAX_SOURCE_CHARS}
            placeholder={t("news.sourcePlaceholder")}
            onChange={(e) => {
              setSource(e.target.value);
            }}
            className="mt-1 h-11 w-full rounded-xl border border-line bg-white px-3 text-[15px] font-semibold"
          />
        </div>
        <p className="rounded-2xl bg-dost-soft text-dost-deep px-3 py-2.5 text-[14px] font-bold flex items-center gap-2">
          <Icon id="i-info" className="w-4 h-4 flex-none" />
          {t("news.note")}
        </p>
        <p className="text-[13.5px] font-semibold min-h-[1.25rem]" role="status" aria-live="polite">
          {offline ? (
            <span className="text-bear-deep">{t("news.offline")}</span>
          ) : notice?.kind === "busy" ? (
            <span className="text-bear-deep">
              <Icon id="i-warn" className="inline w-3.5 h-3.5 mr-1 align-[-2px]" />
              {t("news.busy")}{" "}
              {notice.id && (
                <Link to={`/shock/${notice.id}`} className="underline text-dost-deep">
                  {t("news.watchIt")}
                </Link>
              )}
            </span>
          ) : notice?.kind === "error" ? (
            <span className="text-bear-deep">
              <Icon id="i-warn" className="inline w-3.5 h-3.5 mr-1 align-[-2px]" />
              {notice.text}
            </span>
          ) : null}
        </p>
        <div className="flex items-center gap-3">
          <p className="flex-1 text-[13px] font-semibold text-muted">{t("news.footHelper")}</p>
          <button type="button" className="btn-sec h-[52px] px-5" onClick={onClose}>
            {t("news.cancel")}
          </button>
          <button
            type="button"
            className="btn-go h-[52px] px-5 text-[17px] flex items-center gap-2"
            disabled={!canSend}
            aria-describedby={messageId}
            aria-keyshortcuts="Control+Enter Meta+Enter"
            onClick={() => void submit()}
          >
            {sending ? (
              <span
                className="w-4 h-4 rounded-full border-[3px] border-white/40 border-t-white animate-spin motion-reduce:hidden"
                aria-hidden="true"
              />
            ) : (
              <Icon id="i-sparkle" className="w-5 h-5" />
            )}
            {sending ? t("news.sending") : t("news.submit")}
          </button>
        </div>
      </div>
    </Modal>
  );
}
