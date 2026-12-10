import { useId, useState, type SyntheticEvent } from "react";
import { Link } from "react-router";
import Modal from "@/components/ui/Modal";
import { useLang } from "@/i18n";
import { duration, inr } from "@/lib/format";
import type { Run } from "@/types";

interface Props {
  /** undefined = closed; null = a full run; a list = retry only those tickers. */
  pending: string[] | null | undefined;
  /** The last finished run, for its time and cost. */
  lastRun: Run | null;
  total: number;
  onCancel: () => void;
  /** Start the run with the owner's run key. */
  onConfirm: (key: string) => void;
}

/**
 * "Start a new run?": states what it costs before anything is sent (a run spends paid AI calls). Only the
 * project owner can start one (issue #70), so it asks for the owner's run key and offers everyone else the
 * latest run instead. The key lives only in this dialog: it is never stored.
 */
export default function RunConfirm({ pending, lastRun, total, onCancel, onConfirm }: Props) {
  const { t, lang } = useLang();
  let body: string;
  if (pending) body = t("home.confirmRetry", { names: pending.join(", ") });
  else if (lastRun)
    body = t("home.confirmBody", {
      n: total,
      time: duration(lastRun.cost.seconds, lang),
      inr: inr(lastRun.cost.inr),
    });
  else body = t("home.confirmBodyFirst");

  return (
    <Modal open={pending !== undefined} onClose={onCancel} title={t("home.confirmTitle")}>
      <p className="text-[15px] font-medium">{body}</p>
      <KeyForm onCancel={onCancel} onConfirm={onConfirm} />
    </Modal>
  );
}

/** The owner's key and the three ways out. Mounted only while the dialog is open, so the key starts empty. */
function KeyForm({ onCancel, onConfirm }: Pick<Props, "onCancel" | "onConfirm">) {
  const { t } = useLang();
  const [key, setKey] = useState("");
  const fieldId = useId();
  const noteId = useId();
  const ready = key.trim() !== "";

  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (ready) onConfirm(key.trim());
  };

  return (
    <form onSubmit={submit} className="mt-3">
      <p id={noteId} className="text-[13px] text-muted font-medium">
        {t("home.confirmOwner")}
      </p>
      <label htmlFor={fieldId} className="mt-3 block text-[13px] font-bold">
        {t("home.runKey")}
      </label>
      <input
        id={fieldId}
        type="password"
        autoComplete="off"
        spellCheck={false}
        maxLength={256}
        value={key}
        aria-describedby={noteId}
        onChange={(e) => {
          setKey(e.target.value);
        }}
        className="mt-1 w-full h-11 rounded-xl border border-line bg-white px-3 text-[15px] font-bold"
      />
      <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
        <Link to="/behind" className="mr-auto text-[15px] text-dost font-bold">
          {t("home.seeLatest")}
        </Link>
        <button type="button" className="btn-sec h-11 px-4 text-[15px]" onClick={onCancel}>
          {t("home.cancel")}
        </button>
        <button type="submit" className="btn-pri h-11 px-4 text-[15px]" disabled={!ready}>
          {t("home.confirmStart")}
        </button>
      </div>
    </form>
  );
}
