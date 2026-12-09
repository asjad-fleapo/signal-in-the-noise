import { Link } from "react-router";
import { useListenControl } from "@/features/explain/listenContext";
import { useLang } from "@/i18n";
import { istShort, num, pct } from "@/lib/format";
import { Icon } from "@/components/ui/Sprite";
import { useAppStateContext } from "@/hooks/useAppState";
import { useShellData } from "./ShellData";
import { useNavTicker } from "./useNavTicker";

/** Indices whose day change is shown; VIX and USD/INR show the level only. */
const SHOW_CHANGE = new Set(["NIFTY50", "SENSEX", "BANKNIFTY"]);
/** Labels shown with "…" when the strip could not load. */
const STRIP_LABELS = ["NIFTY 50", "SENSEX", "BANK NIFTY", "INDIA VIX", "USD/INR"];
const CHANGE_DECIMALS = 2;

/** Market strip, data age, language switch and the Listen button. */
export default function TopBar() {
  const { t, lang, setLang } = useLang();
  const { market } = useShellData();
  const app = useAppStateContext();
  const m = market.data;

  return (
    <header className="top">
      <div className="flex items-center gap-4 num" aria-label={t("top.stripAria")}>
        {m
          ? m.indices.map((i) => (
              <span key={i.key} className="tick">
                <small>{i.label}</small>
                {num(i.value)}
                {SHOW_CHANGE.has(i.key) && i.change_pct !== null ? (
                  <span className={i.change_pct >= 0 ? "up" : "down"}>
                    {i.change_pct >= 0 ? "▲" : "▼"} {pct(Math.abs(i.change_pct), CHANGE_DECIMALS, false)}
                  </span>
                ) : null}
              </span>
            ))
          : market.loading
            ? STRIP_LABELS.map((l) => <span key={l} className="sk h-4 w-24" />)
            : STRIP_LABELS.map((l) => (
                <span key={l} className="tick">
                  <small>{l}</small>…
                </span>
              ))}
      </div>

      {/* Stale, closed and offline words (spec 20): they come from the app state, so ?state= can force them. */}
      <span
        className="text-[11.5px] font-semibold text-muted flex items-center gap-1.5 whitespace-nowrap"
        role="status"
        aria-label={t("top.statusAria")}
      >
        <Icon id="i-clock" className="w-3.5 h-3.5" />
        {m ? (
          <>
            {app.offline ? t("top.asOf", { time: istShort(m.as_of, lang) }) : istShort(m.as_of, lang)} ·{" "}
            {app.closed || !m.market_open ? t("top.closed") : t("top.open", { n: m.delayed_minutes })}
            {app.stale ? (
              <span className="ml-1 rounded-md bg-skep-soft text-skep-deep px-1.5 py-px text-[10.5px] font-extrabold">
                {t("top.old")}
                {app.staleMinutes !== null ? ` · ${t("top.staleFor", { n: app.staleMinutes })}` : null}
              </span>
            ) : null}
          </>
        ) : market.error ? (
          t("top.unavailable")
        ) : null}
      </span>

      <div className="ml-auto flex items-center gap-2.5">
        <div className="seg !rounded-xl !p-[3px]" role="group" aria-label={t("top.langAria")}>
          <button
            type="button"
            className="lang-en !py-1.5 !px-3 !text-[13px] !rounded-[9px] !bg-transparent !shadow-none"
            aria-pressed={lang === "en"}
            onClick={() => setLang("en")}
          >
            EN
          </button>
          <button
            type="button"
            className="lang-hi deva !py-1.5 !px-3 !text-[13px] !rounded-[9px] !bg-transparent !shadow-none"
            aria-pressed={lang === "hi"}
            onClick={() => setLang("hi")}
          >
            हिं
          </button>
        </div>
        <ListenButton />
      </div>
    </header>
  );
}

const LISTEN_CLASS = "btn-sec h-9 px-3.5 !rounded-xl text-[13px] flex items-center gap-1.5";

/**
 * Top-bar Listen (spec 00 §3, spec 18 §10). On a page with a player (Explain) it drives the same `useSpeech`
 * instance as the card's button, so both stay in sync; it is hidden when the browser has no voice.
 * Elsewhere it opens the Explain card of the stock in view and starts reading it (`?listen=1`).
 */
function ListenButton() {
  const { t } = useLang();
  const control = useListenControl();
  const ticker = useNavTicker();

  if (!control) {
    return (
      <Link to={`/explain/${ticker}?listen=1`} className={LISTEN_CLASS}>
        <Icon id="i-speaker" className="w-4 h-4 text-dost" />
        {t("top.listen")}
      </Link>
    );
  }
  if (control.status === "unavailable") return null;
  const playing = control.status === "playing";
  return (
    <button
      className={LISTEN_CLASS}
      type="button"
      onClick={control.toggle}
      disabled={control.status === "loading"}
      aria-pressed={playing}
    >
      <Icon id={playing ? "i-pause" : "i-speaker"} className="w-4 h-4 text-dost" />
      {t("top.listen")}
    </button>
  );
}
