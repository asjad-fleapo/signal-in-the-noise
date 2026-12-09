import { Link } from "react-router";
import DotGrid from "@/components/ui/DotGrid";
import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import type { Forecast, ShockDiff } from "@/types";

/** At most this many tiles fit the column without scrolling. */
export const MAX_TILES = 4;

interface Props {
  /** Stocks to show, in order. */
  tickers: readonly string[];
  forecasts: Forecast[];
  /** `now`: committed chances (frame 10). `updating`: greyed "was" tiles during a run (frame 11). */
  mode: "now" | "updating";
  /** Changes streamed so far; a tile shows its new number only once its own diff has arrived. */
  diffs?: ShockDiff[];
  /** The run ended without the team (a stop): the pill says "unchanged" instead of "updating…". */
  unchanged?: boolean;
}

/** The watched stocks' chances, read-only. Nothing here changes on submit (spec 10 Logic 7). */
export default function WatchGrid({ tickers, forecasts, mode, diffs = [], unchanged = false }: Props) {
  const { t, lang } = useLang();
  const shown = tickers.slice(0, MAX_TILES);
  const byTicker = new Map(forecasts.map((f) => [f.ticker, f]));

  if (mode === "now") {
    return (
      <ul className="grid grid-cols-2 gap-3" aria-label={t("shock.tilesAria")}>
        {shown.map((ticker) => {
          const f = byTicker.get(ticker);
          return (
            <li key={ticker}>
              <Link
                to={`/research/${ticker}`}
                className="card p-3 block hover:border-dost"
                aria-label={f ? t("shock.tileAria", { ticker, p: f.p_yes }) : ticker}
              >
                <span className="flex items-baseline justify-between">
                  <span className="text-[15px] font-extrabold">{ticker}</span>
                  <span className="text-[12.5px] text-muted font-semibold">{f?.sector}</span>
                </span>
                <span className="mt-1 flex items-baseline gap-1.5">
                  <span className="text-[38px] font-extrabold leading-none num text-dost-deep">
                    {f ? f.p_yes : t("shock.notAvailable")}
                  </span>
                  {f && <span className="text-[13px] font-bold text-muted">{kit("outOf", lang)}</span>}
                  {f?.prev && (
                    <span className="ml-auto text-[12.5px] font-semibold text-muted">
                      {t("shock.wasN", { n: f.prev.p_yes })}
                    </span>
                  )}
                </span>
                {f && (
                  <span className="mt-2 block">
                    <DotGrid p={f.p_yes} was={f.prev?.p_yes} size={9} gap={3} />
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between">
        <p className="text-[15px] font-extrabold">{t("shock.beforeHeader")}</p>
        <span className="h-7 px-2.5 rounded-full bg-wait-soft text-wait-deep text-[13px] font-extrabold flex items-center gap-1.5">
          {!unchanged && (
            <span
              className="w-3.5 h-3.5 rounded-full border-2 border-[#C9C3DB] border-t-wait-deep animate-spin motion-reduce:hidden"
              aria-hidden="true"
            />
          )}
          {unchanged ? t("shock.unchanged") : t("shock.updating")}
        </span>
      </div>
      <ul className="mt-2 grid grid-cols-4 gap-2" aria-label={t("shock.beforeHeader")}>
        {shown.map((ticker) => {
          const f = byTicker.get(ticker);
          const d = diffs.find((x) => x.ticker === ticker);
          const before = d?.before ?? f?.p_yes;
          return (
            <li key={ticker} className="rounded-2xl bg-white border border-line px-1 py-2 text-center">
              <p className="text-[12.5px] font-extrabold text-wait-deep truncate">{ticker}</p>
              {d ? (
                <>
                  <p className="text-[30px] font-extrabold leading-tight num">
                    <span className="old text-[20px] mr-1">{d.before}</span>
                    <span className="text-dost-deep">{d.after}</span>
                  </p>
                  <p className={`text-[12.5px] font-bold num ${d.after < d.before ? "down" : "up"}`}>
                    <span aria-hidden="true">
                      {d.after < d.before ? "▼" : "▲"} {Math.abs(d.after - d.before)}
                    </span>
                    <span className="sr-only">
                      {kit(d.after < d.before ? "changeDown" : "changeUp", lang, {
                        n: Math.abs(d.after - d.before),
                        was: d.before,
                      })}
                    </span>
                  </p>
                </>
              ) : (
                <>
                  <p className="text-[30px] font-extrabold leading-tight num text-[#8E88A2]">
                    {before ?? t("shock.notAvailable")}
                  </p>
                  <p className="text-[12.5px] font-semibold text-muted">{t("shock.was")}</p>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
