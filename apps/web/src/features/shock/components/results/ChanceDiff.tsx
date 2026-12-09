import DotGrid from "@/components/ui/DotGrid";
import ReceiptChip from "@/components/ui/ReceiptChip";
import { useLang } from "@/i18n";
import { dateLong } from "@/lib/format";
import type { Receipt, ShockDiff } from "@/types";
import { useCountUp } from "./hooks";

/** Pale tone of the "before" grid: decorative next to the number (spec 12 §9). */
const BEFORE_TONE = "#B4AEEA";

interface Props {
  diff: ShockDiff;
  /** Receipts known for this stock (new ones from the shock, older ones from its research doc). */
  receipts: Receipt[];
  /** The forecast's resolution date ("2027-01-06"), for the question line; null until known. */
  resolvesOn: string | null;
  /** Play the one-time reveal (live arrival without reduced motion). */
  animate: boolean;
  onReceipt: (label: string) => void;
}

/**
 * The hero stock: before and now as dot grids (lost dots ringed, gained dots green), the old number struck,
 * the new one large, ▼/▲ with the number, the range, then the one-line why with its receipts.
 */
export default function ChanceDiff({ diff, receipts, resolvesOn, animate, onReceipt }: Props) {
  const { t, lang } = useLang();
  const now = useCountUp(diff.before, diff.after, animate);
  const delta = diff.after - diff.before;
  const n = Math.abs(delta);
  const up = delta > 0;
  const nowAria =
    delta === 0
      ? t("shockResult.gridNowSameAria", { p: diff.after })
      : t(up ? "shockResult.gridNowGainAria" : "shockResult.gridNowLostAria", { p: diff.after, n });
  return (
    <div className="flex flex-col gap-2.5">
      <div className="card !rounded-[22px] px-4 py-3 flex items-center gap-5">
        <div className="flex gap-4 flex-none">
          <div>
            <div role="img" aria-label={t("shockResult.gridBeforeAria", { p: diff.before })}>
              <DotGrid p={diff.before} size={8} gap={3} tone={BEFORE_TONE} />
            </div>
            <p className="mt-1.5 text-[13px] font-bold text-muted num" aria-hidden="true">
              {t("shockResult.gridBefore", { p: diff.before })}
            </p>
          </div>
          <div>
            <div role="img" aria-label={nowAria}>
              <DotGrid p={now} was={diff.before} size={8} gap={3} />
            </div>
            <p className="mt-1.5 text-[13px] font-bold num" aria-hidden="true">
              {t("shockResult.gridNow", { p: diff.after })}
              {n > 0 && (
                <span className={up ? "text-bull-deep" : "text-coral-deep"}>
                  {" · "}
                  {t(up ? "shockResult.gainedN" : "shockResult.lostN", { n })}
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="min-w-0">
          <p className="text-[17px] font-extrabold truncate">{diff.name}</p>
          <p className="flex items-baseline gap-2 num">
            <span className="old text-[24px]">{diff.before}</span>
            <span className="text-[20px] text-muted" aria-hidden="true">
              →
            </span>
            <span className="text-[52px] font-extrabold leading-none" data-testid="hero-number">
              {now}
            </span>
          </p>
          <p className="mt-1.5 flex flex-wrap items-center gap-2 text-[13.5px] font-bold">
            {n > 0 && (
              <span
                className={`rounded-full px-2 py-0.5 num ${up ? "bg-bull-soft text-bull-deep" : "bg-bear-soft text-bear-deep"}`}
              >
                <span aria-hidden="true">
                  {up ? "▲" : "▼"} {n}
                </span>
                <span className="sr-only">
                  {t(up ? "shockResult.upBy" : "shockResult.downBy", { n, was: diff.before })}
                </span>
              </span>
            )}
            <span className="text-muted num">
              {t("shockResult.range", { lo: diff.band_after[0], hi: diff.band_after[1] })}
            </span>
          </p>
          <p className="mt-1 text-[13px] font-semibold text-muted">
            {resolvesOn
              ? t("shockResult.question", { date: dateLong(resolvesOn, lang) })
              : t("shockResult.questionNoDate")}
          </p>
        </div>
      </div>
      <p className="text-[15.5px] font-semibold leading-snug">
        <b>{t("shockResult.whyLead")}</b> <span lang="en">{diff.why}</span>
      </p>
      {diff.receipts.length > 0 && (
        <ul className="flex flex-wrap items-center gap-2" aria-label={t("shockResult.whyLead")}>
          {diff.receipts.map((label) => {
            const r = receipts.find((x) => x.label === label);
            const isNew = r?.is_new === true;
            return (
              <li key={label} className="flex items-center gap-1.5">
                <ReceiptChip label={label} chip={r?.chip ?? label} isNew={isNew} size="lg" onOpen={onReceipt} />
                {isNew && (
                  <span className="rounded-md bg-coral-soft text-coral-deep text-[12px] font-extrabold px-1.5 py-0.5 uppercase tracking-wide">
                    {t("shockResult.newTag")}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
