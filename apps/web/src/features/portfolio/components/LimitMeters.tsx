import { useLang } from "@/i18n";
import { METER_STATES } from "@/i18n/labels";
import { pct } from "@/lib/format";
import type { Limit, Portfolio } from "@/types";
import { LIMIT_MARK, anyBreach, limitSubject, meterFill } from "./bookModel";
import Pill, { type PillTone } from "./Pill";

const LABEL = {
  position: "portfolio.limitPosition",
  sector: "portfolio.limitSector",
  drawdown: "portfolio.limitDrawdown",
} as const satisfies Record<Limit["key"], string>;

const TONE: Record<Limit["state"], PillTone> = { ok: "ok", near: "near", breach: "over" };

/** One decimal unless whole (9.2%, 27%, −8%); the drawdown reading always has one (0.0%). */
function show(n: number, key: Limit["key"]): string {
  return pct(n, key === "drawdown" || !Number.isInteger(n) ? 1 : 0, false);
}

/** The three safety limits (spec 15 §3.3): current, limit mark, a word state. States come from the API. */
export default function LimitMeters({ portfolio }: { portfolio: Portfolio }) {
  const { t } = useLang();
  return (
    <section
      className="card px-[18px] py-3.5 h-[118px] flex-none grid grid-cols-[150px_1fr_1fr_1fr] gap-7 items-center"
      aria-label={t("portfolio.limitsTitle")}
    >
      <div>
        <h2 className="text-[15px] font-extrabold leading-tight">{t("portfolio.limitsTitle")}</h2>
        <p
          className={`text-[12.5px] font-medium leading-snug mt-1 ${anyBreach(portfolio.limits) ? "text-bear-deep" : "text-muted"}`}
        >
          {anyBreach(portfolio.limits) ? t("portfolio.breachLine") : t("portfolio.limitsHelp")}
        </p>
      </div>
      {portfolio.limits.map((limit) => (
        <LimitMeter key={limit.key} limit={limit} subject={subjectFor(portfolio, limit.key, t)} />
      ))}
    </section>
  );
}

function subjectFor(portfolio: Portfolio, key: Limit["key"], t: ReturnType<typeof useLang>["t"]): string | null {
  return key === "drawdown" ? t("portfolio.dayN", { n: portfolio.day }) : limitSubject(portfolio, key);
}

function LimitMeter({ limit, subject }: { limit: Limit; subject: string | null }) {
  const { t, lang } = useLang();
  const state = METER_STATES[limit.state];
  const label = t(LABEL[limit.key]);
  const drawdown = limit.key === "drawdown";
  const of = t(drawdown ? "portfolio.ofStop" : "portfolio.ofLimit", { limit: show(limit.limit, "position") });
  const sentence = t(drawdown ? "portfolio.meterAriaDrawdown" : "portfolio.meterAria", {
    label,
    current: Math.abs(limit.current).toFixed(1),
    limit: String(Math.abs(limit.limit)),
    state: state.label[lang].toLowerCase(),
  });
  return (
    <div className="min-w-0">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[14px] font-bold truncate">{label}</h3>
        <Pill tone={TONE[limit.state]}>{state.label[lang]}</Pill>
      </div>
      <p className="mt-0.5 whitespace-nowrap truncate">
        <b className="text-[28px] leading-[34px] font-extrabold num">{show(limit.current, limit.key)}</b>{" "}
        <span className="text-[13px] font-semibold text-muted num">
          {of}
          {subject ? ` · ${subject}` : ""}
        </span>
      </p>
      <div className="meter mt-1.5" role="img" aria-label={sentence}>
        <span
          className={`${state.fill} min-w-1`}
          style={{ width: `${String(meterFill(limit.current, limit.limit))}%` }}
        />
        <i className="lim" style={{ left: `${String(LIMIT_MARK)}%` }} />
      </div>
    </div>
  );
}
