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
  onConfirm: () => void;
}

/** "Start a new run?": states what it costs before anything is sent (a run spends paid AI calls). */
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
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className="btn-sec h-11 px-4 text-[15px]" onClick={onCancel}>
          {t("home.cancel")}
        </button>
        <button type="button" className="btn-pri h-11 px-4 text-[15px]" onClick={onConfirm}>
          {t("home.confirmStart")}
        </button>
      </div>
    </Modal>
  );
}
