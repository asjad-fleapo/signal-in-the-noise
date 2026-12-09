import AgentAvatar from "@/components/ui/AgentAvatar";
import { useLang } from "@/i18n";
import type { Calibration, Portfolio, Research } from "@/types";
import ChancePanel from "./ChancePanel";
import ExplainLinks from "./ExplainLinks";
import ForAgainst from "./ForAgainst";
import PracticeCard from "./PracticeCard";
import SupportStrip from "./SupportStrip";
import VerdictCard from "./VerdictCard";

interface Props {
  research: Research;
  calibration: Calibration | null;
  portfolio: Portfolio | null;
  activeReceipt: string | null;
  onReceipt: (label: string) => void;
  onSeeChat: () => void;
  onAdded: (weightPct: number) => void;
  onAddFailed: () => void;
}

/** The verdict tab (spec 04): the Judge's thesis on the left, the chance and the paper practice card on the right. */
export default function VerdictPanel({ research, calibration, portfolio, activeReceipt, onReceipt, ...rest }: Props) {
  const { t } = useLang();
  const { verdict, forecast } = research;
  if (!verdict || !forecast) {
    return (
      <div className="card p-6 flex items-center gap-4" role="status">
        <AgentAvatar agent="judge" size={44} />
        <p className="text-[15px] font-semibold flex-1">{t("research.verdictWaiting")}</p>
        <button type="button" className="btn-sec h-11 px-4" onClick={rest.onSeeChat}>
          {t("research.watchChat")}
        </button>
      </div>
    );
  }
  return (
    <div className="grid grid-cols-[1fr_520px] gap-5 items-start">
      <div className="space-y-4 min-w-0">
        <VerdictCard
          verdict={verdict}
          receipts={research.receipts}
          runId={research.run_id}
          generatedAt={research.generated_at}
          activeReceipt={activeReceipt}
          onReceipt={onReceipt}
        />
        <ForAgainst forPoints={verdict.for_points} againstPoints={verdict.against_points} />
        <section className="card p-4" aria-labelledby="support-title">
          <div className="flex items-center justify-between">
            <h2 id="support-title" className="text-[15px] font-extrabold">
              {t("research.supportTitle")}
            </h2>
            {research.receipts.length > 0 && (
              <button
                type="button"
                className="text-[13px] font-bold text-dost min-h-11"
                onClick={() => onReceipt(research.receipts[0].label)}
              >
                {t("research.seeAll", { n: research.receipts.length })}
              </button>
            )}
          </div>
          <SupportStrip support={research.support} />
        </section>
        <ExplainLinks ticker={research.ticker} />
      </div>
      <div className="space-y-4 min-w-0">
        <ChancePanel forecast={forecast} calibrationNote={research.calibration_note} calibration={calibration} />
        <PracticeCard
          research={research}
          forecast={forecast}
          verdict={verdict}
          portfolio={portfolio}
          onAdded={rest.onAdded}
          onFailed={rest.onAddFailed}
        />
      </div>
    </div>
  );
}
