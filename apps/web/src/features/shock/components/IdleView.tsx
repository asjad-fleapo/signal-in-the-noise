import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import GuardrailLine from "@/components/ui/GuardrailLine";
import Skeleton from "@/components/ui/Skeleton";
import { Icon } from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import Toast from "@/components/ui/Toast";
import { useApi } from "@/hooks/useApi";
import { useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import { apiGet, apiPostForm, toApiError } from "@/lib/api";
import { dateLong, opposite } from "@/lib/format";
import type { ForecastsResponse, Run } from "@/types";
import {
  DEFAULT_PRESET,
  FORECASTS_PATH,
  type PresetKey,
  PRESETS,
  RUNS_PATH,
  SHOCK_ID_RE,
  SHOCK_WATCH,
  presetByKey,
} from "./constants";
import { deriveSteps } from "./deriveSteps";
import { type ShockDraft, draftError, draftFromPreset, emptyDraft, toFormData } from "./draft";
import LastRerunCost from "./LastRerunCost";
import ScenarioPicker from "./ScenarioPicker";
import ShockForm from "./ShockForm";
import ShockHeader from "./ShockHeader";
import StepList from "./StepList";
import WatchGrid from "./WatchGrid";

const RESTING_STEPS = deriveSteps(null);

/** Router state a result screen passes back with "Try again": the text to refill the composer with. */
export interface ShockIdleState {
  refill?: string;
}
/** Router state the idle screen passes to the live one. */
export interface ShockLiveRouteState {
  startedAt: number;
}

type Busy = { kind: "shock"; id: string | null } | { kind: "run" } | null;

function refillFrom(state: unknown): string | null {
  const refill = (state as ShockIdleState | null)?.refill;
  return typeof refill === "string" && refill !== "" ? refill : null;
}

/** The shock running now, from the runs list (the 409 body's `shock_id` does not reach `ApiError`). */
async function runningShockId(): Promise<string | null> {
  try {
    const { runs } = await apiGet<{ runs: Run[] }>(RUNS_PATH);
    const id = runs.find((r) => r.kind === "shock" && r.status === "running")?.shock?.id ?? null;
    return id && SHOCK_ID_RE.test(id) ? id : null;
  } catch {
    return null;
  }
}

function isTyping(el: EventTarget | null): boolean {
  return el instanceof HTMLElement && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

/** Frame 10: pick a sample or paste an item, see the seven steps and the chances as they stand. */
export default function IdleView() {
  const { t, lang } = useLang();
  const navigate = useNavigate();
  const location = useLocation();
  const { offline } = useAppStateContext();
  const messageId = useId();
  const refill = refillFrom(location.state);

  const [preset, setPreset] = useState<PresetKey | null>(refill ? null : DEFAULT_PRESET);
  const [draft, setDraft] = useState<ShockDraft>(() =>
    refill ? { ...emptyDraft(), text: refill } : draftFromPreset(presetByKey(DEFAULT_PRESET)),
  );
  const [sending, setSending] = useState(false);
  const [busy, setBusy] = useState<Busy>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const inFlight = useRef(false);

  const forecasts = useApi<ForecastsResponse>(FORECASTS_PATH);
  const runs = useApi<{ runs: Run[] }>(RUNS_PATH);
  const lastShock = runs.data?.runs.find((r) => r.kind === "shock" && r.status === "done") ?? null;
  const fc = forecasts.data;
  const noForecasts = fc !== null && fc.forecasts.length === 0;
  const error = preset ? null : draftError(draft);
  const canSend = !sending && !offline && error === null && !noForecasts;

  const choose = useCallback((key: PresetKey) => {
    setPreset(key);
    setDraft(draftFromPreset(presetByKey(key)));
    setBusy(null);
  }, []);

  const submit = useCallback(async () => {
    if (!canSend || inFlight.current) return; // a second click or Ctrl+Enter never starts a second check
    inFlight.current = true;
    setSending(true);
    setBusy(null);
    setFailed(null);
    try {
      const res = await apiPostForm<{ shock_id: string; feed_id: string }>("/api/shock", toFormData(draft, preset));
      const state: ShockLiveRouteState = { startedAt: Date.now() };
      void navigate(`/shock/${res.shock_id}`, { state });
    } catch (e) {
      const err = toApiError(e);
      if (err.code === "shock_in_progress") setBusy({ kind: "shock", id: await runningShockId() });
      else if (err.code === "run_in_progress") setBusy({ kind: "run" });
      else if (err.code === "file_too_large") setFailed(t("shock.errSize"));
      else if (err.code === "unsupported_file" || err.code === "file_type") setFailed(t("shock.errType"));
      else setFailed(t("shock.sendFailed"));
      setSending(false);
    } finally {
      inFlight.current = false;
    }
  }, [canSend, draft, preset, navigate, t]);

  // Presenter keys: 1–3 pick a sample outside text fields; Ctrl/Cmd + Enter presses the big button.
  const submitRef = useRef(submit);
  useEffect(() => {
    submitRef.current = submit;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        void submitRef.current();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
      const preset = PRESETS[Number(e.key) - 1] as (typeof PRESETS)[number] | undefined;
      if (preset && !sending) choose(preset.key);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [choose, sending]);

  const lead = fc?.forecasts.find((f) => SHOCK_WATCH.includes(f.ticker)) ?? fc?.forecasts[0];
  const pill = offline
    ? { tone: "warn" as const, text: t("shock.pillOffline") }
    : sending
      ? { tone: "running" as const, text: t("shock.starting") }
      : { tone: "ready" as const, text: t("shock.pillReady") };

  return (
    <div className="h-full flex flex-col">
      <ShockHeader
        eyebrow={t("page.shock")}
        lead={t("shock.titleIdleLead")}
        tail={t("shock.titleIdleTail")}
        pill={pill}
      />
      <div className="mt-4 flex-1 min-h-0 grid grid-cols-[360px_380px_1fr] gap-5">
        <section className="flex flex-col min-h-0" aria-labelledby="shock-col1">
          <h2 id="shock-col1" className="text-[13px] font-extrabold text-coral-deep tracking-wider uppercase">
            {t("shock.col1Label")}
          </h2>
          <p className="mt-0.5 text-[15px] font-bold">{t("shock.col1Sub")}</p>
          <div className="mt-2.5">
            <ScenarioPicker value={preset} onChange={choose} disabled={sending} />
          </div>
          <div className="mt-3 flex-1 min-h-0 flex flex-col">
            <ShockForm
              draft={draft}
              error={error}
              messageId={messageId}
              disabled={sending}
              onChange={(d) => {
                setPreset(null);
                setDraft(d);
                setBusy(null);
              }}
            />
          </div>
          <button
            type="button"
            className="btn-go mt-3 h-16 w-full text-[21px] flex items-center justify-center gap-2.5 flex-none"
            disabled={!canSend}
            aria-describedby={messageId}
            aria-keyshortcuts="Control+Enter Meta+Enter"
            onClick={() => void submit()}
          >
            {sending ? (
              <span
                className="w-5 h-5 rounded-full border-[3px] border-white/40 border-t-white animate-spin motion-reduce:hidden"
                aria-hidden="true"
              />
            ) : (
              <Icon id="i-sparkle" className="w-6 h-6" />
            )}
            {sending ? t("shock.starting") : t("shock.go")}
          </button>
          <p className="mt-2.5 text-[13.5px] font-semibold text-center flex-none" role="status">
            {busy?.kind === "shock" ? (
              <span className="text-bear-deep">
                {t("shock.busyRunning")}{" "}
                {busy.id && (
                  <Link to={`/shock/${busy.id}`} className="underline text-dost-deep">
                    {t("shock.watchIt")}
                  </Link>
                )}
              </span>
            ) : busy?.kind === "run" ? (
              <span className="text-bear-deep">{t("shock.busyFullRun")}</span>
            ) : (
              <span className="text-muted">{t("shock.underGo")}</span>
            )}
          </p>
        </section>

        <section className="flex flex-col min-h-0" aria-labelledby="shock-col2">
          <h2 id="shock-col2" className="text-[13px] font-extrabold text-coral-deep tracking-wider uppercase">
            {t("shock.col2Label")}
          </h2>
          <p className="mt-0.5 text-[15px] font-bold">{t("shock.col2SubIdle")}</p>
          <div className="mt-2.5 card !rounded-[22px] p-2">
            <StepList steps={RESTING_STEPS} showHints />
          </div>
          <div className="mt-3 rounded-[20px] border-2 border-dashed border-[#DAD6F6] px-4 py-3 flex items-start gap-2.5">
            <Icon id="i-info" className="w-5 h-5 flex-none text-dost" />
            <p className="text-[14px] font-semibold leading-snug">
              {t("shock.stopNote")} <b>{t("shock.stopNoteBold")}</b>
            </p>
          </div>
        </section>

        <section className="flex flex-col min-h-0" aria-labelledby="shock-col3">
          <h2 id="shock-col3" className="text-[13px] font-extrabold text-coral-deep tracking-wider uppercase">
            {t("shock.col3Label")}
          </h2>
          {fc && fc.forecasts.length > 0 && (
            <p className="mt-0.5 text-[15px] font-bold">
              {t("shock.col3Sub", { date: dateLong(fc.run.resolves_on, lang) })}{" "}
              <span className="text-muted font-semibold">· {t("shock.runNo", { id: fc.run.id })}</span>
            </p>
          )}
          <div className="mt-2.5">
            {fc === null && forecasts.status !== "error" ? (
              <div className="grid grid-cols-2 gap-3">
                {SHOCK_WATCH.map((ticker) => (
                  <Skeleton key={ticker} h={150} />
                ))}
              </div>
            ) : fc === null ? (
              <StateCard kind="error" title={t("shock.forecastsError")} size="panel" focusOnMount={false} />
            ) : noForecasts ? (
              <StateCard
                kind="empty"
                title={t("shock.forecastsEmpty")}
                action={{ label: t("shock.goHome"), onClick: () => void navigate("/"), icon: "chev" }}
              />
            ) : (
              <WatchGrid tickers={SHOCK_WATCH} forecasts={fc.forecasts} mode="now" />
            )}
          </div>
          <div className="mt-3">
            <LastRerunCost run={lastShock} />
          </div>
          <p className="mt-3 text-[15px] font-extrabold flex items-center gap-2">
            <Icon id="i-lock" className="w-4 h-4" />
            {t("shock.lockLine")}
          </p>
          {lead ? (
            <p className="mt-2 gr">
              <Icon id="i-cap" />
              <span>
                <b>{t("shock.grLead")}</b> {t("shock.grBody", { p: lead.p_yes, q: opposite(lead.p_yes) })}
              </span>
            </p>
          ) : (
            <GuardrailLine className="mt-2" />
          )}
        </section>
      </div>
      {failed && (
        <Toast
          message={failed}
          tone="error"
          action={{ label: t("shock.tryAgain"), onClick: () => void submit() }}
          onDismiss={() => {
            setFailed(null);
          }}
        />
      )}
    </div>
  );
}
