import { useLang } from "@/i18n";
import type { Run } from "@/types";
import { istClock } from "./format";

/** Lines shown (spec 19 §3: `max = 7`). */
export const LOG_LINES = 7;

interface Props {
  lines: NonNullable<Run["log"]>;
  max?: number;
}

/** The last few lines of the run's own log, selectable text on ink. The log is always English (spec 19 §7). */
export default function RunLog({ lines, max = LOG_LINES }: Props) {
  const { t } = useLang();
  const shown = lines.slice(-max);
  if (shown.length === 0) return <p className="mt-2 text-[13px] font-semibold text-muted">{t("behind.logEmpty")}</p>;
  return (
    <pre
      lang="en"
      className="mt-2 rounded-2xl bg-ink text-[#E9E6F5] font-mono text-[12.5px] leading-[21px] px-3.5 py-2.5 overflow-hidden whitespace-pre num"
      data-testid="run-log"
    >
      {shown.map((l, i) => (
        <span key={`${l.at}-${String(i)}`} className="block truncate">
          <span className="text-[#9A94AC]">{istClock(l.at)}</span> {l.text}
        </span>
      ))}
    </pre>
  );
}
