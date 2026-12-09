import { useLang } from "@/i18n";
import {
  CHART,
  axisRange,
  bucketFor,
  bucketLabel,
  calloutFor,
  points,
  splitBuckets,
  ticks,
  xOf,
  yOf,
  type Bucket,
} from "./chartGeometry";

interface Props {
  buckets: Bucket[];
  /** The chance whose bucket gets the coral dot and the callout (the selected row's first forecast). */
  selected: number | null;
  /** The finding in words, read by screen readers instead of the drawing. */
  label: string;
}

const INK = "var(--color-ink)";
const MUTED = "var(--color-muted)";
const LINE = "var(--color-line)";
const DOST = "var(--color-dost)";
const CORAL = "var(--color-coral)";
const HL = "var(--color-hl)";
/** Where along the diagonal the "perfect" label sits, and its rotation (the diagonal's angle). */
const PERFECT_AT = 0.55;
const DIAGONAL_DEG = (-Math.atan((CHART.bottom - CHART.top) / (CHART.right - CHART.left)) * 180) / Math.PI;

/**
 * Backtest calibration, hand-drawn SVG (spec 07, Logic 7): one dot per bucket with n ≥ 20 at (said, happened),
 * a dashed "perfect" diagonal, the "too sure" triangle and a callout on the selected bucket.
 * A visually hidden table carries the same numbers for screen readers.
 */
export default function CalibrationChart({ buckets, selected, label }: Props) {
  const { t } = useLang();
  const { shown, hidden } = splitBuckets(buckets);
  const axis = axisRange(shown);
  const dots = points(shown, axis);
  const pick = selected === null ? null : bucketFor(selected, shown);
  const picked = dots.find((d) => d.bucket === pick) ?? null;
  const callout = picked ? calloutFor(picked, dots) : null;
  const { left, right, top, bottom } = CHART;
  const px = left + PERFECT_AT * (right - left);
  const py = bottom - PERFECT_AT * (bottom - top) - 5;

  return (
    <figure className="mt-1.5">
      <svg
        viewBox={`0 0 ${String(CHART.width)} ${String(CHART.height)}`}
        width={CHART.width}
        height={CHART.height}
        className="block"
        role="img"
        aria-label={label}
      >
        <rect x={left} y={top} width={right - left} height={bottom - top} rx="8" fill="#FFFDF9" stroke={LINE} />
        <path
          d={`M${String(left)} ${String(bottom)} L${String(right)} ${String(top)} L${String(right)} ${String(bottom)} Z`}
          fill="var(--color-coral-soft)"
          opacity=".65"
        />
        <g stroke={LINE} strokeWidth="1">
          {ticks(axis)
            .filter((v) => v !== axis.lo)
            .map((v) => (
              <g key={v}>
                <line x1={xOf(v, axis)} y1={top} x2={xOf(v, axis)} y2={bottom} />
                <line x1={left} y1={yOf(v, axis)} x2={right} y2={yOf(v, axis)} />
              </g>
            ))}
        </g>
        <line x1={left} y1={bottom} x2={right} y2={top} stroke={INK} strokeWidth="1.6" strokeDasharray="5 5" />
        <text
          x={px}
          y={py}
          fontSize="10.5"
          fill={INK}
          fontWeight="700"
          transform={`rotate(${DIAGONAL_DEG.toFixed(1)} ${String(px)} ${String(py)})`}
        >
          {t("report.chartPerfect")}
        </text>
        {dots.length > 1 ? (
          <polyline
            points={dots.map((d) => `${String(d.x)},${String(d.y)}`).join(" ")}
            fill="none"
            stroke={DOST}
            strokeWidth="2.2"
            strokeLinejoin="round"
          />
        ) : null}
        {dots.map((d) => (
          <circle
            key={d.bucket.lo}
            data-testid="cal-dot"
            cx={d.x}
            cy={d.y}
            r={d === picked ? Math.max(d.r, 6.8) : d.r}
            fill={d === picked ? CORAL : DOST}
            stroke="#fff"
            strokeWidth={d === picked ? 2.5 : 2}
          />
        ))}
        {picked && callout ? (
          <g data-testid="cal-callout" fontSize="10" fontWeight="700">
            <line
              x1={callout.lineFrom.x}
              y1={callout.lineFrom.y}
              x2={callout.lineTo.x}
              y2={callout.lineTo.y}
              stroke={INK}
              strokeWidth="1.5"
            />
            <rect x={callout.x} y={callout.y} width={callout.w} height={callout.h} rx="8" fill={INK} />
            <text x={callout.x + callout.w / 2} y={callout.y + 14} textAnchor="middle" fill="#fff">
              {t("report.calloutSaid", { range: bucketLabel(picked.bucket) })}
            </text>
            <text x={callout.x + callout.w / 2} y={callout.y + 27} textAnchor="middle" fill={HL}>
              {t("report.calloutHappened", { pct: Math.round(picked.bucket.happened_pct), n: picked.bucket.n })}
            </text>
          </g>
        ) : null}
        <g fontSize="10" fill={MUTED} fontWeight="600" textAnchor="middle">
          {ticks(axis).map((v) => (
            <text key={v} x={xOf(v, axis)} y={bottom + 14}>
              {v}
            </text>
          ))}
          <text x={(left + right) / 2} y={CHART.height - 6} fontWeight="700" fill={INK}>
            {t("report.chartX")}
          </text>
        </g>
        <g fontSize="10" fill={MUTED} fontWeight="600" textAnchor="end">
          {ticks(axis).map((v) => (
            <text key={v} x={left - 5} y={yOf(v, axis) + 3}>
              {v}
            </text>
          ))}
        </g>
        <text
          x="10"
          y={(top + bottom) / 2}
          fontSize="10"
          fill={INK}
          fontWeight="700"
          textAnchor="middle"
          transform={`rotate(-90 10 ${String((top + bottom) / 2)})`}
        >
          {t("report.chartY")}
        </text>
      </svg>
      <ul className="mt-0.5 flex items-center justify-between gap-2 text-[10.5px] font-semibold">
        <li className="flex items-center gap-1 min-w-0 text-coral-deep">
          <span className="w-2.5 h-2.5 rounded-sm bg-coral-soft border border-coral flex-none" aria-hidden="true" />
          <span className="truncate">{t("report.chartTooSure")}</span>
        </li>
        <li className="flex items-center gap-1 min-w-0 text-muted">
          <span className="w-2.5 h-2.5 rounded-full bg-dost flex-none" aria-hidden="true" />
          <span className="truncate">{t("report.chartBigger")}</span>
        </li>
      </ul>
      <table className="sr-only">
        <caption>{t("report.bucketTable")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("report.bucketSaid")}</th>
            <th scope="col">{t("report.bucketHappened")}</th>
            <th scope="col">{t("report.bucketN")}</th>
          </tr>
        </thead>
        <tbody>
          {buckets.map((b) => (
            <tr key={b.lo}>
              <td>{bucketLabel(b)}</td>
              <td>{Math.round(b.happened_pct)}</td>
              <td>{b.n}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {hidden.length > 0 ? (
        <figcaption className="mt-1 text-[11.5px] text-muted font-semibold">
          {t("report.hiddenNote", { list: hidden.map((b) => `${bucketLabel(b)} (n=${String(b.n)})`).join(", ") })}
        </figcaption>
      ) : null}
    </figure>
  );
}
