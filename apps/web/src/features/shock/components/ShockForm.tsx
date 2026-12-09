import { type ChangeEvent, useId, useState } from "react";
import { Icon } from "@/components/ui/Sprite";
import { type StringKey, useLang } from "@/i18n";
import { MAX_TEXT_CHARS, PDF_MIME, type ShockMode } from "./constants";
import { type DraftError, type ShockDraft, fileError, linkDomain } from "./draft";
import LinkPreview from "./LinkPreview";

const MODES: { mode: ShockMode; icon: string; label: StringKey }[] = [
  { mode: "text", icon: "i-clip", label: "shock.modeText" },
  { mode: "link", icon: "i-link", label: "shock.modeLink" },
  { mode: "pdf", icon: "i-upload", label: "shock.modePdf" },
];

const DRAFT_ERROR_WORDS: Record<DraftError, StringKey> = {
  empty: "shock.errEmpty",
  short: "shock.errShort",
  long: "shock.errLong",
  url: "shock.errUrl",
  type: "shock.errType",
  size: "shock.errSize",
};

interface Props {
  draft: ShockDraft;
  /** Every user edit, including a mode switch. */
  onChange: (draft: ShockDraft) => void;
  /** Why the draft cannot be sent, or null; shown under the composer. */
  error: DraftError | null;
  /** Id of the message line, so the submit button can point at it with `aria-describedby`. */
  messageId: string;
  disabled?: boolean;
  /** `page` is the projector size of frame 10; `modal` is the add-item modal of frame 09. */
  variant?: "page" | "modal";
}

/** Paste text, give a link or attach a PDF. Text is kept exactly as typed and rendered as text only. */
export default function ShockForm({ draft, onChange, error, messageId, disabled = false, variant = "page" }: Props) {
  const { t } = useLang();
  const fieldId = useId();
  const [refused, setRefused] = useState<"type" | "size" | null>(null);
  const big = variant === "page" ? "text-[20px]" : "text-[16px]";
  const over = draft.text.length > MAX_TEXT_CHARS;
  const shown = refused ?? error;
  const domain = linkDomain(draft.url);

  const edit = (patch: Partial<ShockDraft>) => {
    setRefused(null);
    onChange({ ...draft, ...patch });
  };

  const pickFile = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = ""; // the same file can be chosen again after a refusal
    if (!f) return;
    const bad = fileError(f);
    onChange({ ...draft, file: bad ? null : f, sampleFile: null });
    setRefused(bad);
  };

  const label: StringKey =
    draft.mode === "text" ? "shock.composerLabel" : draft.mode === "link" ? "shock.linkLabel" : "shock.pdfLabel";

  return (
    <div className="card !rounded-[22px] p-4 flex flex-col flex-1 min-h-0">
      <label htmlFor={fieldId} className="text-[13px] font-extrabold text-muted">
        {t(label)}
      </label>

      {draft.mode === "text" && (
        <>
          <textarea
            id={fieldId}
            value={draft.text}
            disabled={disabled}
            rows={3}
            spellCheck={false}
            autoCorrect="off"
            placeholder={t("shock.composerPlaceholder")}
            aria-invalid={error === "long" || error === "short"}
            aria-describedby={messageId}
            onChange={(e) => {
              edit({ text: e.target.value });
            }}
            className={`mt-1.5 w-full resize-none bg-transparent font-bold leading-snug outline-none placeholder:text-muted placeholder:font-semibold ${big}`}
          />
          {draft.source && (
            <div className="mt-2">
              <LinkPreview title={draft.source.label} domain={draft.source.domain} badge={draft.source.badge} />
            </div>
          )}
        </>
      )}

      {draft.mode === "link" && (
        <>
          <input
            id={fieldId}
            type="url"
            inputMode="url"
            value={draft.url}
            disabled={disabled}
            placeholder={t("shock.linkPlaceholder")}
            aria-invalid={error === "url"}
            aria-describedby={messageId}
            onChange={(e) => {
              edit({ url: e.target.value });
            }}
            className={`mt-1.5 w-full rounded-xl border border-line bg-white px-3 py-2 font-bold ${big}`}
          />
          {domain && (
            <div className="mt-2">
              <LinkPreview title={domain} domain={domain} badge={domain.slice(0, 3).toUpperCase()} />
            </div>
          )}
        </>
      )}

      {draft.mode === "pdf" && (
        <div className="mt-2">
          {draft.sampleFile || draft.file ? (
            <p className="h-14 rounded-2xl bg-cream border border-line px-3 flex items-center gap-3">
              <span className="w-9 h-9 rounded-xl bg-skep-soft text-skep-deep grid place-items-center flex-none">
                <Icon id="i-doc" className="w-5 h-5" />
              </span>
              <span className="min-w-0 text-[15px] font-bold truncate">
                {draft.sampleFile
                  ? t("shock.fileChip", { name: draft.sampleFile.name, pages: draft.sampleFile.pages })
                  : t("shock.fileSize", {
                      name: draft.file?.name ?? "",
                      mb: ((draft.file?.size ?? 0) / 1_048_576).toFixed(1),
                    })}
              </span>
              <button
                type="button"
                disabled={disabled}
                aria-label={t("shock.removeFile")}
                onClick={() => {
                  edit({ file: null, sampleFile: null });
                }}
                className="btn-ghost ml-auto size-11 grid place-items-center flex-none"
              >
                <Icon id="i-x" className="w-4 h-4" />
              </button>
            </p>
          ) : (
            <input
              id={fieldId}
              type="file"
              accept={`${PDF_MIME},.pdf`}
              disabled={disabled}
              aria-describedby={messageId}
              onChange={pickFile}
              className="block w-full text-[14px] font-semibold file:mr-3 file:h-10 file:px-3 file:rounded-xl file:border file:border-line file:bg-white file:font-bold"
            />
          )}
        </div>
      )}

      <p
        id={messageId}
        className={`mt-2 text-[13px] font-semibold min-h-[1.25rem] ${shown && shown !== "empty" ? "text-bear-deep" : "text-muted"}`}
        aria-live="polite"
      >
        {shown && (
          <>
            {shown !== "empty" && <Icon id="i-warn" className="inline w-3.5 h-3.5 mr-1 align-[-2px]" />}
            {t(DRAFT_ERROR_WORDS[shown])}
          </>
        )}
      </p>

      <div className="mt-auto pt-2 flex items-center gap-2 text-[13px] font-bold">
        <div className="flex gap-2" role="group" aria-label={t("shock.modesAria")}>
          {MODES.map((m) => (
            <button
              key={m.mode}
              type="button"
              disabled={disabled}
              aria-pressed={draft.mode === m.mode}
              onClick={() => {
                edit({ mode: m.mode });
              }}
              className={`h-9 px-3 rounded-full border flex items-center gap-1.5 ${
                draft.mode === m.mode ? "bg-dost-soft border-dost text-dost-deep" : "bg-white border-line"
              }`}
            >
              <Icon id={m.icon} className="w-4 h-4" />
              {t(m.label)}
            </button>
          ))}
        </div>
        {draft.mode === "text" && (
          <span className={`ml-auto text-[12.5px] font-semibold num ${over ? "text-bear-deep" : "text-muted"}`}>
            {t("shock.counter", { n: draft.text.length.toLocaleString("en-IN") })}
          </span>
        )}
      </div>
    </div>
  );
}
