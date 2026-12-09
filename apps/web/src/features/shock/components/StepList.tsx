import CheckLine from "@/components/ui/CheckLine";
import ReceiptChip from "@/components/ui/ReceiptChip";
import { Icon } from "@/components/ui/Sprite";
import { type StringKey, useLang } from "@/i18n";
import { AGENT_LABELS } from "@/i18n/labels";
import type { ShockStep } from "@/types";
import type { StepView } from "./deriveSteps";
import { stepSeconds } from "./format";
import type { StepState } from "./shockReducer";

/** Title and one-line hint of each step: the one source for frames 10–14 (spec 10 Logic 8). */
const STEP_WORDS: Record<ShockStep, { title: StringKey; hint: StringKey }> = {
  received: { title: "shock.stepReceived", hint: "shock.stepReceivedHint" },
  scan: { title: "shock.stepScan", hint: "shock.stepScanHint" },
  verify: { title: "shock.stepVerify", hint: "shock.stepVerifyHint" },
  research: { title: "shock.stepResearch", hint: "shock.stepResearchHint" },
  debate: { title: "shock.stepDebate", hint: "shock.stepDebateHint" },
  judge: { title: "shock.stepJudge", hint: "shock.stepJudgeHint" },
  risk: { title: "shock.stepRisk", hint: "shock.stepRiskHint" },
};

/** Every state has an icon and a word, never colour alone (spec 11 §9). */
const STATE_LOOK: Record<StepState, { icon: string | null; word: StringKey }> = {
  pending: { icon: null, word: "shock.statePending" },
  active: { icon: null, word: "shock.stateActive" },
  done: { icon: "i-check", word: "shock.stateDone" },
  fail: { icon: "i-x", word: "shock.stateFail" },
  warn: { icon: "i-warn", word: "shock.stateWarn" },
  skip: { icon: null, word: "shock.notNeeded" },
};

interface Props {
  steps: StepView[];
  /** Epoch ms of the last tick, for the active step's "10 s…" counter. */
  now?: number;
  /** Frame 10 shows each step's hint; the live frames show what happened instead. */
  showHints?: boolean;
  activeReceipt?: string | null;
  onReceipt?: (label: string) => void;
}

/** The seven steps as an ordered list: pending, active, done, fail, warn, or skipped ("Not needed"). */
export default function StepList({ steps, now = 0, showHints = false, activeReceipt = null, onReceipt }: Props) {
  const { t } = useLang();
  return (
    <ol className="steps" aria-label={t("shock.stepsAria")} aria-live={showHints ? undefined : "polite"}>
      {steps.map((s) => (
        <StepRow
          key={s.key}
          step={s}
          now={now}
          showHint={showHints}
          activeReceipt={activeReceipt}
          onReceipt={onReceipt}
        />
      ))}
    </ol>
  );
}

interface RowProps {
  step: StepView;
  now: number;
  showHint: boolean;
  activeReceipt: string | null;
  onReceipt?: (label: string) => void;
}

function StepRow({ step: s, now, showHint, activeReceipt, onReceipt }: RowProps) {
  const { t, lang } = useLang();
  const look = STATE_LOOK[s.state];
  const settled = s.state === "done" || s.state === "fail" || s.state === "warn";
  const running = s.state === "active" && s.activeAt !== null && now >= s.activeAt;
  const names = (agents: StepView["spoke"]) =>
    agents.map((a) => AGENT_LABELS[a].name[lang]).join(` ${t("shock.and")} `);

  return (
    <li
      className={`step ${s.state === "pending" ? "" : s.state}`.trim()}
      aria-current={s.state === "active" ? "step" : undefined}
    >
      <span className="bx">{look.icon ? <Icon id={look.icon} /> : s.n}</span>
      <div className="min-w-0">
        <p className="st !text-[18px] flex items-baseline justify-between gap-2">
          <span>
            <span className="sr-only">{s.n}. </span>
            {t(STEP_WORDS[s.key].title)}
            <span className="sr-only"> · {t(look.word)}</span>
            {s.state === "active" && (
              <span className="hidden motion-reduce:inline text-[13px] font-bold text-dost-deep" aria-hidden="true">
                {" "}
                · {t("shock.stateActive")}
              </span>
            )}
          </span>
          {settled && s.ms !== null && (
            <span className="text-[13px] font-semibold text-muted num whitespace-nowrap">
              {t("shock.msShort", { s: stepSeconds(s.ms) })}
            </span>
          )}
          {running && (
            <span className="text-[13px] font-bold text-dost-deep num whitespace-nowrap" aria-hidden="true">
              {t("shock.secondsRunning", { s: Math.floor((now - (s.activeAt ?? now)) / 1_000) })}
            </span>
          )}
        </p>
        {showHint && s.state === "pending" && <p className="sd">{t(STEP_WORDS[s.key].hint)}</p>}
        {s.state === "skip" && <p className="sd">{t("shock.notNeeded")}</p>}
        {s.broke && <p className="sd !text-ink !font-bold">{t("shock.brokeStep")}</p>}
        {s.receipts.length > 0 && (
          <p className="sd">
            {s.receipts.length === 1 ? t("shock.addedOne") : t("shock.addedMany", { n: s.receipts.length })}
          </p>
        )}
        {!s.broke && s.detail && s.checks.length === 0 && s.receipts.length === 0 && s.state !== "skip" && (
          <p className={`sd ${s.state === "fail" ? "!text-ink !font-bold" : ""}`.trim()}>{s.detail}</p>
        )}
        {s.checks.length > 0 && (
          <div className={`mt-0.5 ${s.key === "scan" ? "flex flex-wrap gap-x-4" : ""}`.trim()}>
            {s.state === "fail" && s.detail && <p className="sd !text-ink !font-bold">{s.detail}</p>}
            {s.checks.map((c) => (
              <CheckLine key={c.key} state={c.state} detail={c.note ?? undefined}>
                {c.text}
              </CheckLine>
            ))}
          </div>
        )}
        {s.receipts.length > 0 && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            {s.receipts.map((r) => (
              <span key={r.label} className="flex items-center gap-2">
                <ReceiptChip
                  label={r.label}
                  chip={r.chip}
                  isNew
                  size="lg"
                  active={activeReceipt === r.label}
                  onOpen={(l) => onReceipt?.(l)}
                />
                <span className="rounded-md bg-coral-soft text-coral-deep text-[12.5px] font-extrabold px-1.5 py-0.5 tracking-wide">
                  {t("shock.newTag")}
                </span>
              </span>
            ))}
          </div>
        )}
        {s.key === "debate" && (s.spoke.length > 0 || s.typing) && (
          <p className="sd !text-dost-deep !font-semibold">
            {s.spoke.length > 0 && t("shock.spokeLine", { names: names(s.spoke) })}
            {s.spoke.length > 0 && s.typing && " "}
            {s.typing && t("shock.typingLine", { name: names([s.typing]) })}
          </p>
        )}
      </div>
    </li>
  );
}
