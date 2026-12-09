import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import AgentAvatar from "@/components/ui/AgentAvatar";
import { Icon } from "@/components/ui/Sprite";
import TrustBadge from "@/components/ui/TrustBadge";
import { useConsent } from "@/hooks/useConsent";
import { useLang } from "@/i18n";
import { AGENT_LABELS } from "@/i18n/labels";
import { browserWantsHindi, canPersist, safeNext } from "@/lib/consent";
import { useFocusTrap } from "@/lib/focusTrap";
import type { Agent } from "@/types";
import AckCheckbox from "./components/AckCheckbox";
import GuardrailList, { type GuardrailItem } from "./components/GuardrailList";
import LangPicker from "./components/LangPicker";
import OnboardingPoint from "./components/OnboardingPoint";

const AGENTS: Agent[] = ["bull", "bear", "skeptic", "judge"];

/** Escape does nothing here: the only way out is the acknowledgement (spec 01 §2). */
const stay = () => undefined;

/**
 * First run (spec 01): what this app is and is not, before any number is readable. The shell underneath is
 * `LockedShell` (inert, no data); the only exit is ticking the box and pressing the button.
 */
export default function Onboarding() {
  const { t, lang, setLang } = useLang();
  const { accept } = useConsent();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [checked, setChecked] = useState(false);
  const [persists] = useState(canPersist);
  const card = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useFocusTrap(card, true, stay);
  useEffect(() => {
    heading.current?.focus(); // after the trap's own focus move: screen readers start at the title
  }, []);
  useEffect(() => {
    if (browserWantsHindi()) setLang("hi");
  }, [setLang]);

  const start = () => {
    accept(lang);
    void navigate(safeNext(params.get("next")), { replace: true });
  };

  const promises: GuardrailItem[] = [
    { icon: "i-cap", bold: t("onboarding.promise1Bold"), rest: t("onboarding.promise1Rest") },
    { icon: "i-rupee", bold: t("onboarding.promise2Bold"), rest: t("onboarding.promise2Rest") },
    { icon: "i-info", bold: t("onboarding.promise3Bold") },
    { icon: "i-tri", bold: t("onboarding.promise4Bold"), rest: t("onboarding.promise4Rest") },
  ];

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4">
      <div className="scrim" aria-hidden="true" data-testid="scrim" />
      <section
        ref={card}
        role="dialog"
        aria-modal="true"
        aria-labelledby="ob-title"
        className="relative w-[940px] max-w-full max-h-full overflow-y-auto bg-white rounded-sheet shadow-pop p-8"
      >
        <div className="flex items-center gap-4">
          <span className="w-14 h-14 rounded-2xl bg-dost grid place-items-center text-white flex-none">
            <Icon id="logo" className="w-8 h-8" />
          </span>
          <div className="flex-1">
            <p className="eyebrow">{t("onboarding.eyebrow")}</p>
            <h1
              id="ob-title"
              ref={heading}
              tabIndex={-1}
              className="text-[30px] font-extrabold tracking-tight leading-tight"
            >
              {t("onboarding.title")}
            </h1>
          </div>
          <div className="text-right">
            <div className="flex -space-x-2.5 justify-end">
              {AGENTS.map((a) => (
                <AgentAvatar key={a} agent={a} size={48} className="rounded-full ring-4 ring-white" />
              ))}
            </div>
            <p className="mt-1 text-[12.5px] font-bold text-muted">
              {AGENTS.map((a) => AGENT_LABELS[a].name[lang]).join(" · ")}
            </p>
          </div>
        </div>

        <ol className="mt-5 grid grid-cols-3 gap-4">
          <OnboardingPoint n={1} label={t("onboarding.point1Label")} title={t("onboarding.point1Title")}>
            <p className="mt-1 text-[13.5px] text-muted font-medium leading-snug">{t("onboarding.point1Body")}</p>
          </OnboardingPoint>
          <OnboardingPoint n={2} label={t("onboarding.point2Label")} title={t("onboarding.point2Title")}>
            <p className="mt-1 text-[13.5px] text-muted font-medium leading-snug">{t("onboarding.point2Body")}</p>
            <p className="mt-1.5">
              <span className="rc !cursor-default">
                <span className="rc-i">
                  <Icon id="i-doc" />
                </span>
                <span className="rc-t">{t("onboarding.point2Sample")}</span>
              </span>
            </p>
          </OnboardingPoint>
          <OnboardingPoint n={3} label={t("onboarding.point3Label")} title={t("onboarding.point3Title")}>
            <p className="mt-1.5">
              <TrustBadge trust="rejected" />
            </p>
          </OnboardingPoint>
        </ol>

        <div className="mt-4 rounded-card bg-dost-soft p-5">
          <div className="flex items-baseline gap-3">
            <h2 className="text-[22px] font-extrabold text-dost-deep leading-tight">{t("onboarding.promiseTitle")}</h2>
            <p className="hand text-[21px] leading-none">{t("onboarding.promiseNote")}</p>
          </div>
          <GuardrailList items={promises} />
        </div>

        <div className="mt-4 flex items-center gap-5">
          <LangPicker
            value={lang}
            onChange={setLang}
            label={t("onboarding.langLabel")}
            names={{ en: t("onboarding.langEn"), hi: t("onboarding.langHi") }}
          />
          <AckCheckbox checked={checked} onChange={setChecked} label={t("onboarding.ack")} />
        </div>

        <button
          type="button"
          className="mt-4 btn-pri w-full h-14 text-[17px] flex items-center justify-center gap-2"
          disabled={!checked}
          onClick={start}
        >
          {t("onboarding.start")}
          <Icon id="i-chev" className="w-5 h-5" />
        </button>
        <p className="mt-2 text-center text-[12px] text-muted font-semibold">
          {persists ? t("onboarding.smallPrint") : t("onboarding.smallPrintUnsaved")}
        </p>
      </section>
    </div>
  );
}
