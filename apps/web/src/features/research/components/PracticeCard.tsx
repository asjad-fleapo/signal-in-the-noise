import { useState } from "react";
import { Link } from "react-router";
import { PaperTag } from "@/components/ui/BacktestTag";
import Meter from "@/components/ui/Meter";
import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import { apiPost, toApiError } from "@/lib/api";
import { inr } from "@/lib/format";
import { heldWeight, POSITION_LIMIT_PCT, previewTrade, SECTOR_LIMIT_PCT, type TradePreview } from "@/lib/limits";
import type { Forecast, Portfolio, Research, Verdict } from "@/types";
import { weight } from "./logic";

interface Props {
  research: Pick<Research, "ticker" | "name" | "sector" | "holding">;
  forecast: Forecast;
  verdict: Verdict;
  /** The live paper book from the shell; null while it loads (the server still checks every limit). */
  portfolio: Portfolio | null;
  onAdded: (weightPct: number) => void;
  onFailed: () => void;
}

/** Float slack when comparing weights rounded to one decimal. */
const EPS = 1e-9;

/** Two limit meters for the preview, with "Fits" / "Over the limit" taken from the client check. */
function Meters({ preview, sector }: { preview: TradePreview; sector: string }) {
  const { t } = useLang();
  return (
    <div className="mt-3 grid grid-cols-2 gap-4">
      <Meter
        label={t("research.meterStock")}
        current={preview.positionAfter}
        limit={POSITION_LIMIT_PCT}
        state={preview.positionOk ? "ok" : "breach"}
      />
      <Meter
        label={t(preview.sectorChanges ? "research.sectorBecomes" : "research.sectorStays", { sector })}
        current={preview.sectorAfter}
        limit={SECTOR_LIMIT_PCT}
        state={preview.sectorOk ? "ok" : "breach"}
      />
    </div>
  );
}

/** "Want to practise with it?": the Judge's size, the limit check before the click, and the paper add (spec 04). */
export default function PracticeCard({ research, forecast, verdict, portfolio, onAdded, onFailed }: Props) {
  const { t } = useLang();
  const [busy, setBusy] = useState(false);
  const [added, setAdded] = useState<number | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const w = verdict.suggested_weight_pct;
  const held = Math.max(
    research.holding?.weight_pct ?? 0,
    portfolio ? heldWeight(portfolio, research.ticker) : 0,
    added ?? 0,
  );
  const preview = portfolio ? previewTrade(portfolio, research.ticker, research.sector, w) : null;

  const add = async () => {
    setBusy(true);
    setRefusal(null);
    try {
      const body = { ticker: research.ticker, target_weight_pct: w, forecast_id: forecast.id };
      await apiPost("/api/portfolio/paper-trades", body);
      setAdded(w);
      onAdded(w);
    } catch (e: unknown) {
      const err = toApiError(e);
      if (err.status === 422 || err.status === 409) setRefusal(err.detail);
      else onFailed();
    } finally {
      setBusy(false);
    }
  };

  const tooBig =
    preview && !preview.paused && !preview.fits
      ? !preview.sectorOk
        ? t("research.tooBig", {
            sector: research.sector,
            after: weight(preview.sectorAfter),
            max: weight(preview.maxAllowedPct),
          })
        : !preview.positionOk
          ? t("research.tooBigStock", { limit: weight(POSITION_LIMIT_PCT), max: weight(preview.maxAllowedPct) })
          : t("research.maxFits", { max: weight(preview.maxAllowedPct) })
      : null;

  const body = () => {
    if (w <= 0) return <p className="mt-2 text-[14px] font-medium">{t("research.suggestsNone")}</p>;
    if (preview?.paused) return <p className="mt-2 text-[14px] font-medium">{t("research.paused")}</p>;
    if (held >= w - EPS) {
      return (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-bull-soft px-4 py-3">
          <p className="flex items-center gap-2 font-bold text-bull-deep text-[15px]">
            <Icon id="i-check" className="w-5 h-5" />
            {t("research.held", { w: weight(held) })}
          </p>
          <Link
            to="/portfolio"
            className="font-bold text-dost underline underline-offset-2 min-h-11 grid place-items-center"
          >
            {t("research.openPortfolio")}
          </Link>
        </div>
      );
    }
    return (
      <>
        {preview ? (
          <Meters preview={preview} sector={research.sector} />
        ) : (
          <p className="mt-3 text-[13px] text-muted">{t("research.loadingPortfolio")}</p>
        )}
        {(refusal ?? tooBig) && (
          <p className="mt-3 text-[13.5px] font-semibold text-bear-deep" role="alert">
            {refusal ?? tooBig}
          </p>
        )}
        <button
          type="button"
          className="mt-3.5 btn-pri w-full h-12 text-[16px]"
          disabled={busy || tooBig !== null}
          onClick={() => void add()}
        >
          {busy ? t("research.adding") : t("research.add")}
        </button>
      </>
    );
  };

  return (
    <section className="card p-5" aria-labelledby="practice-title">
      <div className="flex items-center gap-2">
        <h2 id="practice-title" className="text-[17px] font-extrabold">
          {t("research.practiceTitle")}
        </h2>
        <PaperTag />
      </div>
      {w > 0 && (
        <p className="mt-1 text-[14px] font-medium">
          {t("research.suggests", { w: weight(w) })}{" "}
          {portfolio && (
            <span className="text-muted num">
              {t("research.suggestsAmount", {
                amount: inr(Math.round((portfolio.start_value * w) / 100 / 1000) * 1000),
              })}
            </span>
          )}
        </p>
      )}
      {body()}
      <p className="gr mt-2.5">
        <Icon id="i-cap" />
        <span>{t("research.paperLine")}</span>
      </p>
    </section>
  );
}
