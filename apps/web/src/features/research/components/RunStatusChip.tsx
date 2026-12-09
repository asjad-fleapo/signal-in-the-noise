import { Link } from "react-router";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { istShort } from "@/lib/format";
import type { Research } from "@/types";

interface Props {
  status: Research["status"];
  runId: number;
  generatedAt: string;
  /** Fetch the research again (the stale chip's "Refresh"). */
  onRefresh: () => void;
}

const TIME = /, (\d\d:\d\d IST)$/;

/** "Run #7 done · 15:30 IST", the reading spinner, the failed note or the amber stale chip (spec 03 §6). */
export default function RunStatusChip({ status, runId, generatedAt, onRefresh }: Props) {
  const { t, lang } = useLang();
  const time = TIME.exec(istShort(generatedAt, lang))?.[1] ?? "";
  const base =
    "rounded-full text-[12.5px] font-bold pl-1.5 pr-3 py-1.5 flex items-center gap-1.5 whitespace-nowrap num";

  if (status === "stale") {
    return (
      <span className={`${base} bg-skep-soft text-skep-deep`} role="status">
        <Icon id="i-clock" className="w-4 h-4" />
        {t("research.runStale", { id: runId })}
        <button type="button" className="underline underline-offset-2 font-extrabold min-h-6" onClick={onRefresh}>
          {t("research.refresh")}
        </button>
      </span>
    );
  }
  const look = {
    ready: { cls: "bg-bull-soft text-bull-deep", icon: "i-check", text: t("research.runDone", { id: runId, time }) },
    running: { cls: "bg-dost-soft text-dost-deep", icon: "i-hourglass", text: t("research.runRunning", { id: runId }) },
    failed: { cls: "bg-bear-soft text-bear-deep", icon: "i-warn", text: t("research.runFailed", { id: runId }) },
  }[status];
  return (
    <Link to="/behind" className={`${base} ${look.cls} min-h-11`}>
      <Icon id={look.icon} className="w-4 h-4" />
      {look.text}
    </Link>
  );
}
