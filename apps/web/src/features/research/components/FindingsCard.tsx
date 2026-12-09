import Skeleton from "@/components/ui/Skeleton";
import { useLang } from "@/i18n";
import type { Research } from "@/types";
import FindingItem from "./FindingItem";
import { readCounts } from "./logic";
import SupportStrip from "./SupportStrip";

interface Props {
  research: Research;
  activeReceipt: string | null;
  onReceipt: (label: string) => void;
}

/** "Read today: 2 result pages, RBI, news …" built from the receipts' source kinds (spec 03 §4). */
function useReadToday(research: Research): string | null {
  const { t } = useLang();
  const c = readCounts(research.receipts);
  const parts = [
    c.filing && (c.filing === 1 ? t("research.readFiling") : t("research.readFilings", { n: c.filing })),
    c.transcript && (c.transcript === 1 ? t("research.readCall") : t("research.readCalls", { n: c.transcript })),
    c.rbi && t("research.readRbi"),
    c.news && t("research.readNews"),
    c.prices && t("research.readPrices"),
    c.user && t("research.readUploads", { n: c.user }),
  ].filter(Boolean);
  return parts.length ? t("research.readToday", { parts: parts.join(", ") }) : null;
}

/** Left card on the team tab: every finding in server order, the cut one included (spec 03). */
export default function FindingsCard({ research, activeReceipt, onReceipt }: Props) {
  const { t } = useLang();
  const readToday = useReadToday(research);
  const running = research.status === "running";
  return (
    <section className="card p-5 flex flex-col min-h-0" aria-labelledby="findings-title">
      <h2 id="findings-title" className="text-[19px] font-extrabold leading-tight">
        {t("research.findingsTitle")}
      </h2>
      <p className="text-[12.5px] text-muted font-semibold mt-0.5">
        {running && research.findings.length === 0 ? t("research.readNothing") : readToday}
      </p>
      {research.findings.length === 0 ? (
        running ? (
          <div className="mt-3.5 space-y-3" aria-hidden="true">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} h={36} decorative />
            ))}
          </div>
        ) : (
          <p className="mt-3.5 text-[14.5px] font-medium">{t("research.noFindings")}</p>
        )
      ) : (
        <ul className="mt-3.5 space-y-3 overflow-y-auto min-h-0 flex-1">
          {research.findings.map((c) => (
            <FindingItem
              key={c.id}
              claim={c}
              receipts={research.receipts}
              activeReceipt={activeReceipt}
              onReceipt={onReceipt}
            />
          ))}
        </ul>
      )}
      <div className="mt-3.5">
        <SupportStrip support={research.support} compact />
      </div>
    </section>
  );
}
