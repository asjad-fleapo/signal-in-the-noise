import { useId } from "react";
import { useLang } from "@/i18n";
import { fmtDuration } from "./format";
import { GEO, type Lane, type Stage, buildTimeline, laneOf } from "./timeline";

/** Agent names are not translated (spec 19 §7). */
const LANE_NAME: Record<Lane, string> = {
  research: "Research",
  bull: "Bull",
  bear: "Bear",
  skeptic: "Skeptic",
  checker: "Checker",
  judge: "Judge",
  explain: "Explain",
};

/** Solid fill for a fresh call and soft fill + outline for a cached one, per agent (spec 19 §3). */
const LANE_TONE: Record<Lane, { solid: string; soft: string }> = {
  research: { solid: "var(--color-dost)", soft: "var(--color-dost-soft)" },
  bull: { solid: "var(--color-bull)", soft: "var(--color-bull-soft)" },
  bear: { solid: "var(--color-bear)", soft: "var(--color-bear-soft)" },
  skeptic: { solid: "var(--color-skep)", soft: "var(--color-skep-soft)" },
  checker: { solid: "var(--color-wait-deep)", soft: "var(--color-wait-soft)" },
  judge: { solid: "var(--color-dost-deep)", soft: "var(--color-dost-soft)" },
  explain: { solid: "var(--color-coral)", soft: "var(--color-coral-soft)" },
};

const AXIS_Y = 196;
const LABEL_Y_OFFSET = 13;

function secs(ms: number, lang: "en" | "hi"): string {
  return fmtDuration(ms / 1000, lang);
}

interface Props {
  ticker: string;
  /** This ticker's stages only (see `stagesFor`). */
  stages: readonly Stage[];
}

/**
 * One stock's path through the team as an inline SVG (no chart library), plus a visually hidden table of the same
 * stages for screen readers. Cached stages are hatched and dashed, never told apart by colour alone.
 */
export default function AgentTimeline({ ticker, stages }: Props) {
  const { t, lang } = useLang();
  const hatch = `hatch-${useId().replace(/:/g, "")}`;
  const tl = buildTimeline(stages);
  const parts = tl.rows
    .map((r) => `${LANE_NAME[r.lane]} ${r.bars.length > 0 ? secs(r.ms, lang) : t("behind.tlNotRun")}`)
    .join(", ");

  return (
    <>
      <svg
        className="mt-1.5 block"
        width={GEO.width}
        height={GEO.height}
        viewBox={`0 0 ${String(GEO.width)} ${String(GEO.height)}`}
        role="img"
        aria-label={t("behind.tlAria", { ticker, parts, total: secs(tl.totalMs, lang) })}
        data-testid="timeline"
      >
        <defs>
          <pattern id={hatch} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="2.4" height="6" fill="var(--color-ink)" opacity=".28" />
          </pattern>
        </defs>
        {tl.box ? (
          <g data-testid="parallel-box">
            <rect
              x={tl.box.x}
              y={tl.box.y}
              width={tl.box.w}
              height={tl.box.h}
              rx="9"
              fill="var(--color-coral-soft)"
              stroke="var(--color-coral)"
              strokeWidth="1.5"
              strokeDasharray="4 3"
            />
          </g>
        ) : null}
        {tl.rows.map((row) => {
          const tone = LANE_TONE[row.lane];
          return (
            <g key={row.lane} data-lane={row.lane}>
              <text x="0" y={row.y + LABEL_Y_OFFSET} fontSize="12.5" fontWeight="700" fill="var(--color-ink)">
                {LANE_NAME[row.lane]}
              </text>
              {row.bars.map((b) =>
                b.cached ? (
                  <g key={b.startMs} data-cached="true">
                    <rect x={b.x} y={row.y} width={b.w} height={GEO.barH} rx="5" fill={tone.soft} />
                    <rect x={b.x} y={row.y} width={b.w} height={GEO.barH} rx="5" fill={`url(#${hatch})`} />
                    <rect
                      x={b.x + 0.75}
                      y={row.y + 0.75}
                      width={Math.max(b.w - 1.5, 0)}
                      height={GEO.barH - 1.5}
                      rx="4.5"
                      fill="none"
                      stroke={tone.solid}
                      strokeWidth="1.5"
                      strokeDasharray="3 2"
                    />
                  </g>
                ) : (
                  <rect
                    key={b.startMs}
                    data-cached="false"
                    x={b.x}
                    y={row.y}
                    width={b.w}
                    height={GEO.barH}
                    rx="5"
                    fill={tone.solid}
                  />
                ),
              )}
              {row.label ? (
                <text
                  x={row.label.x}
                  y={row.y + LABEL_Y_OFFSET}
                  textAnchor={row.label.anchor}
                  fontSize="11.5"
                  fontWeight="700"
                  fill="var(--color-muted)"
                >
                  {secs(row.ms, lang)}
                </text>
              ) : (
                <text
                  x={GEO.labelW}
                  y={row.y + LABEL_Y_OFFSET}
                  fontSize="11.5"
                  fontWeight="600"
                  fill="var(--color-muted)"
                >
                  {t("behind.tlNotRun")}
                </text>
              )}
            </g>
          );
        })}
        <text x={GEO.labelW} y={AXIS_Y} fontSize="11" fontWeight="600" fill="var(--color-muted)">
          0 s
        </text>
        <text
          x={GEO.labelW + GEO.plotW}
          y={AXIS_Y}
          textAnchor="end"
          fontSize="11"
          fontWeight="600"
          fill="var(--color-muted)"
        >
          {secs(tl.totalMs, lang)}
        </text>
      </svg>

      <table className="sr-only">
        <caption>{t("behind.tlCaption", { ticker })}</caption>
        <thead>
          <tr>
            <th scope="col">{t("behind.colAgent")}</th>
            <th scope="col">{t("behind.colStart")}</th>
            <th scope="col">{t("behind.colLength")}</th>
            <th scope="col">{t("behind.colCalls")}</th>
            <th scope="col">{t("behind.colAnswer")}</th>
          </tr>
        </thead>
        <tbody>
          {stages.map((s) => (
            <tr key={`${s.agent}-${String(s.started_ms)}`}>
              <th scope="row">{LANE_NAME[laneOf(s.agent) ?? "research"]}</th>
              <td>{s.started_ms}</td>
              <td>{s.ms}</td>
              <td>{s.calls}</td>
              <td>{s.cached ? t("behind.tlCached") : t("behind.tlFresh")}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-1 flex items-center gap-4 text-[12.5px] font-semibold text-muted">
        <span className="flex items-center gap-1.5">
          <svg width="26" height="12" aria-hidden="true">
            <rect width="26" height="12" rx="4" fill="var(--color-dost)" />
          </svg>
          {t("behind.tlFresh")}
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="26" height="12" aria-hidden="true">
            <rect width="26" height="12" rx="4" fill="var(--color-dost-soft)" />
            <rect width="26" height="12" rx="4" fill={`url(#${hatch})`} />
            <rect
              x=".75"
              y=".75"
              width="24.5"
              height="10.5"
              rx="3.5"
              fill="none"
              stroke="var(--color-dost)"
              strokeWidth="1.5"
              strokeDasharray="3 2"
            />
          </svg>
          {t("behind.tlCached")}
        </span>
        {tl.box ? (
          <span className="flex items-center gap-1.5" data-testid="saved">
            <svg width="26" height="12" aria-hidden="true">
              <rect
                x=".75"
                y=".75"
                width="24.5"
                height="10.5"
                rx="3.5"
                fill="var(--color-coral-soft)"
                stroke="var(--color-coral)"
                strokeWidth="1.5"
                strokeDasharray="3 2"
              />
            </svg>
            {t("behind.tlParallel", { saved: secs(tl.savedMs, lang) })}
          </span>
        ) : null}
      </div>
    </>
  );
}
