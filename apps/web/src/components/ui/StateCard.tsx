import { useEffect, useRef, type ReactNode } from "react";
import type { StateKind } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import { Icon } from "./Sprite";

export type { StateKind };

export interface StateAction {
  label: string;
  onClick: () => void;
  busy?: boolean;
  icon?: "refresh" | "play" | "chev";
}

export interface StateCardProps {
  kind: StateKind;
  /** One or two short sentences. */
  title: string;
  /** One plain sentence of detail. */
  body?: string;
  /** API error code, shown small in mono (error only). */
  code?: string;
  /** Loading only: "12 of 40", "Now: Reliance · Bear is writing". */
  progress?: { done: number; total: number; now?: string };
  /** Offline only: "Still works from this device: …". */
  works?: string;
  /** Offline only: "Paused: …". */
  paused?: string;
  action?: StateAction;
  secondary?: StateAction;
  /** Offline only: seconds until the next automatic try. */
  retryInSeconds?: number;
  /** panel fills a card, inline is one row in a list, banner is a strip above content. */
  size?: "panel" | "inline" | "banner";
  /** Move focus to the primary button on mount. Defaults to true for error and offline panels only. */
  focusOnMount?: boolean;
  children?: ReactNode;
}

interface Look {
  surface: string;
  icon: string;
  iconBg: string;
  button: string;
  role?: "alert" | "status";
}

/** Surface, icon and primary button per kind (spec 20 §3). Colour is never the only signal: each has an icon and words. */
const LOOK: Record<StateKind, Look> = {
  empty: { surface: "bg-cream border border-line", icon: "", iconBg: "", button: "btn-go" },
  loading: { surface: "bg-cream border border-line", icon: "", iconBg: "", button: "btn-sec" },
  error: { surface: "bg-bear-soft", icon: "i-warn", iconBg: "bg-bear", button: "btn-pri", role: "alert" },
  stale: {
    surface: "bg-skep-soft text-skep-deep",
    icon: "i-clock",
    iconBg: "bg-skep",
    button: "btn-sec",
    role: "status",
  },
  closed: { surface: "bg-dost-soft", icon: "i-moon", iconBg: "bg-dost-deep", button: "btn-pri", role: "status" },
  offline: { surface: "bg-wait-soft", icon: "i-wifi-off", iconBg: "bg-wait-deep", button: "btn-pri", role: "alert" },
};

const AGENTS = ["av-bull", "av-bear", "av-skep", "av-judge"] as const;
const BUTTON_ICON = { refresh: "i-refresh", play: "i-play", chev: "i-chev" } as const;

function KindIcon({ kind }: { kind: StateKind }) {
  const look = LOOK[kind];
  if (kind === "empty") {
    return (
      <span className="flex -space-x-2" aria-hidden="true">
        {AGENTS.map((id) => (
          <Icon key={id} id={id} className="w-9 h-9 rounded-full ring-2 ring-cream" />
        ))}
      </span>
    );
  }
  if (kind === "loading") {
    return (
      <span className="flex items-center gap-2 text-dost" aria-hidden="true">
        <Icon id="av-judge" className="w-9 h-9" />
        <span className="typing">
          <i />
          <i />
          <i />
        </span>
      </span>
    );
  }
  return (
    <span
      className={`grid place-items-center w-9 h-9 rounded-full text-white flex-none ${look.iconBg}`}
      aria-hidden="true"
    >
      <Icon id={look.icon} className="w-[18px] h-[18px]" />
    </span>
  );
}

function ActionButton({ action, cls }: { action: StateAction; cls: string }) {
  return (
    <button
      type="button"
      className={`${cls} h-11 px-4 text-[15px] inline-flex items-center gap-2`}
      onClick={action.onClick}
      disabled={action.busy}
      aria-busy={action.busy ? true : undefined}
    >
      {action.icon ? <Icon id={BUTTON_ICON[action.icon]} className="w-4 h-4" /> : null}
      {action.label}
    </button>
  );
}

/**
 * One component for all six states (spec 20): empty, loading, error, stale, market closed, API down.
 * error and offline are `role="alert"`, stale and closed `role="status"`, loading is `aria-busy` with a labelled
 * progress bar. When an error or offline panel replaces content, focus moves to its primary button.
 */
export default function StateCard({
  kind,
  title,
  body,
  code,
  progress,
  works,
  paused,
  action,
  secondary,
  retryInSeconds,
  size = "panel",
  focusOnMount,
  children,
}: StateCardProps) {
  const { t } = useLang();
  const look = LOOK[kind];
  const primaryRef = useRef<HTMLDivElement>(null);
  const takesFocus = focusOnMount ?? (size === "panel" && (kind === "error" || kind === "offline"));

  useEffect(() => {
    if (takesFocus) primaryRef.current?.querySelector("button")?.focus();
  }, [takesFocus]);

  const banner = size === "banner";
  const layout = banner
    ? "flex items-center gap-3 px-4 py-2.5 rounded-2xl"
    : size === "inline"
      ? "flex items-center gap-3 px-4 py-3 rounded-2xl"
      : "flex flex-col items-start gap-3 p-6 rounded-[20px] h-full";
  const Heading = banner ? "p" : "h2";

  return (
    <section
      className={`${look.surface} ${layout}`}
      role={look.role}
      aria-busy={kind === "loading" || undefined}
      data-kind={kind}
    >
      <KindIcon kind={kind} />
      <div className={banner || size === "inline" ? "flex-1 min-w-0" : ""}>
        <Heading className={banner ? "text-[14px] font-extrabold" : "text-[19px] font-extrabold leading-snug"}>
          {title}
        </Heading>
        {body ? <p className="mt-1 text-[13.5px] text-muted font-medium">{body}</p> : null}
        {code ? <p className="mt-1 text-[12px] font-mono text-bear-deep">{t("state.errorCode", { code })}</p> : null}
        {works ? <p className="mt-1 text-[13.5px] font-medium">{works}</p> : null}
        {paused ? <p className="mt-0.5 text-[13.5px] font-medium text-wait-deep">{paused}</p> : null}
      </div>
      {progress ? (
        <div className="w-full">
          <div
            className="meter"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={progress.total}
            aria-valuenow={progress.done}
            aria-label={t("state.progressAria", { done: progress.done, total: progress.total })}
          >
            <span
              className="bg-dost"
              style={{ width: `${String(progress.total ? (progress.done / progress.total) * 100 : 0)}%` }}
            />
          </div>
          {progress.now ? <p className="mt-2 text-[13px] font-semibold text-dost-deep">{progress.now}</p> : null}
        </div>
      ) : null}
      {children}
      {action || secondary ? (
        <div ref={primaryRef} className="flex flex-wrap items-center gap-2">
          {action ? <ActionButton action={action} cls={look.button} /> : null}
          {secondary ? <ActionButton action={secondary} cls="btn-sec" /> : null}
          {retryInSeconds !== undefined ? (
            <span className="text-[12.5px] text-muted font-semibold" aria-live="off">
              {t("state.offlineCountdown", { seconds: retryInSeconds })}
            </span>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
