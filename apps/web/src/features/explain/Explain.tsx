import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import Skeleton from "@/components/ui/Skeleton";
import StateCard from "@/components/ui/StateCard";
import Toast from "@/components/ui/Toast";
import { useLang } from "@/i18n";
import { DEFAULT_TICKER } from "@/lib/lastTicker";
import type { Forecast } from "@/types";
import ChanceDots from "./components/ChanceDots";
import ExplainCard from "./components/ExplainCard";
import GlossaryChips from "./components/GlossaryChips";
import StockPicker, { type PickerOption } from "./components/StockPicker";
import VoicePlayer from "./components/VoicePlayer";
import { usePublishListen, type ListenControl } from "./listenContext";
import { cardBlocks, highlightFor, shownCount } from "./text";
import { useExplainData, type ExplainData } from "./useExplainData";
import { nextRate, toggleSpeech, useSpeech } from "./useSpeech";

/** Pills beside the current stock (spec 17 Logic 2). */
const OTHER_PILLS = 4;

/** Current stock first, then the top others by chance; the stock viewed just before takes the last slot. */
function pickerOptions(
  ticker: string,
  forecasts: Forecast[],
  previous: string | null,
  data: ExplainData,
): PickerOption[] {
  const toOption = (f: Forecast): PickerOption => ({ ticker: f.ticker, name: f.name, p_yes: f.p_yes });
  const own = forecasts.find((f) => f.ticker === ticker);
  const current: PickerOption = own
    ? toOption(own)
    : { ticker, name: data.research?.name ?? ticker, p_yes: data.card?.p_yes ?? null };
  const others = forecasts.filter((f) => f.ticker !== ticker).sort((a, b) => b.p_yes - a.p_yes);
  const top = others.slice(0, OTHER_PILLS);
  const prev = previous === null ? undefined : others.find((f) => f.ticker === previous);
  if (prev && !top.includes(prev) && top.length === OTHER_PILLS) top[OTHER_PILLS - 1] = prev;
  return [current, ...top.map(toOption)];
}

/** Skeleton of the card while it loads: three blocks and a disabled Listen. */
function CardSkeleton() {
  return (
    <div className="card px-6 py-5 flex flex-col gap-6 h-full" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex flex-col gap-2">
          <Skeleton w={110} h={14} decorative />
          <Skeleton w="95%" h={24} decorative />
          <Skeleton w="70%" h={24} decorative />
        </div>
      ))}
      <Skeleton w="100%" h={76} className="mt-auto" decorative />
    </div>
  );
}

/** Explain simply, EN and HI (specs 17-18): the plain-language card, the chance as dots, the glossary and the voice. */
export default function Explain() {
  const { ticker: raw = DEFAULT_TICKER } = useParams();
  const ticker = raw.toUpperCase();
  const { t, lang } = useLang();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const data = useExplainData(ticker, lang);
  const { card, english, research } = data;

  // "Listen in English" (no Hindi voice) and the stock viewed before: both reset with the stock or language.
  const [fallback, setFallback] = useState<{ key: string; on: boolean }>({ key: "", on: false });
  const viewKey = `${ticker}|${lang}`;
  const englishVoice = fallback.key === viewKey && fallback.on && english !== null;
  const [visited, setVisited] = useState<{ now: string; before: string | null }>({ now: ticker, before: null });
  if (visited.now !== ticker) setVisited({ now: ticker, before: visited.now });

  const [toast, setToast] = useState<string | null>(null);
  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);
  const onVoiceError = useCallback(() => {
    setToast(t("explain.voiceStopped"));
  }, [t]);

  const source = englishVoice ? english : card;
  const speech = useSpeech(source?.speech_text ?? "", source?.speech_lang ?? (lang === "hi" ? "hi-IN" : "en-IN"), {
    onError: onVoiceError,
  });
  const { status, play, pause, resume } = speech;

  // Play once the voice is ready, after "Listen in English" or a `?listen=1` link from a Listen press elsewhere.
  const wantPlay = useRef(search.get("listen") === "1");
  useEffect(() => {
    if (!search.has("listen")) return;
    const rest = new URLSearchParams(search);
    rest.delete("listen");
    setSearch(rest, { replace: true });
  }, [search, setSearch]);
  useEffect(() => {
    if (!wantPlay.current || !source || status !== "idle") return;
    wantPlay.current = false;
    play();
  }, [status, source, play]);

  const listenInEnglish = useCallback(() => {
    wantPlay.current = true;
    setFallback({ key: viewKey, on: true });
  }, [viewKey]);

  const toggle = useCallback(() => {
    if (status === "no-voice") listenInEnglish();
    else toggleSpeech({ status, play, pause, resume });
  }, [status, play, pause, resume, listenInEnglish]);

  const control = useMemo<ListenControl>(() => ({ status: card ? status : "loading", toggle }), [card, status, toggle]);
  usePublishListen(control);

  const blocks = card ? cardBlocks(card.paragraphs, card.opposite_line, t("explain.learning")) : [];
  const highlight = highlightFor(speech.sentenceIndex, speech.sentenceCount, shownCount(blocks));

  const pick = (next: string) => {
    void navigate(`/explain/${next}`);
  };
  const openReceipt = (label: string) => {
    void navigate(`/research/${ticker}?tab=team&receipt=${encodeURIComponent(label)}`);
  };

  const name = research?.name ?? data.forecasts.find((f) => f.ticker === ticker)?.name;
  const options = pickerOptions(ticker, data.forecasts, visited.before, data);
  const all = [...data.forecasts]
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((f) => ({ ticker: f.ticker, name: f.name, p_yes: f.p_yes }));
  const forecast = research?.forecast ?? null;
  const pYes = card?.p_yes ?? forecast?.p_yes ?? null;
  const was = forecast && forecast.version > 1 ? forecast.prev?.p_yes : undefined;
  const note =
    data.hindiNote === "pending"
      ? t("explain.hindiPending")
      : data.hindiNote === "failed"
        ? t("explain.hindiFailed")
        : null;

  let body;
  if (card) {
    body = (
      <ExplainCard
        explain={card}
        research={research}
        highlight={highlight}
        note={note}
        onReceipt={openReceipt}
        player={
          <VoicePlayer
            status={status}
            sentenceIndex={speech.sentenceIndex}
            sentenceCount={speech.sentenceCount}
            progress={speech.progress}
            elapsedSec={speech.elapsedSec}
            totalSec={speech.totalSec}
            rate={speech.rate}
            voiceLabel={speech.voiceLabel}
            onToggle={toggle}
            onRate={() => {
              speech.setRate(nextRate(speech.rate));
            }}
            onStop={speech.stop}
            onEnglish={listenInEnglish}
          />
        }
      />
    );
  } else if (data.status === "loading") {
    body = <CardSkeleton />;
  } else if (data.status === "unknown") {
    body = <StateCard kind="empty" title={t("explain.unknownTitle")} body={t("explain.unknownBody")} />;
  } else if (data.status === "not_explained") {
    body = (
      <StateCard
        kind="empty"
        title={t("explain.notExplainedTitle")}
        body={t("explain.notExplainedBody")}
        action={{ label: t("explain.goHome"), onClick: () => void navigate("/"), icon: "chev" }}
      />
    );
  } else {
    body = (
      <StateCard
        kind="error"
        title={t("explain.errorTitle")}
        body={t("explain.errorBody")}
        action={{ label: t("explain.tryAgain"), onClick: data.retry, icon: "refresh" }}
      />
    );
  }

  return (
    <div className={`flex flex-col gap-[14px] h-full ${lang === "hi" ? "deva" : ""}`}>
      <div className="flex items-end justify-between gap-4 h-[56px] flex-none">
        <div className="min-w-0">
          <p className={`eyebrow ${lang === "hi" ? "!tracking-normal !text-[13px]" : ""}`}>{t("explain.eyebrow")}</p>
          <h1 className="text-[26px] font-extrabold tracking-tight leading-tight mt-0.5 truncate">
            {name ? t("explain.title", { name }) : t("page.explain")}
          </h1>
        </div>
        <StockPicker current={ticker} options={options} all={all} onPick={pick} />
      </div>

      <div className="grid grid-cols-[1fr_430px] gap-4 flex-1 min-h-0">
        {body}
        <div className="flex flex-col gap-[14px] min-h-0">
          {pYes === null ? (
            data.status === "loading" ? (
              <Skeleton w="100%" h={330} decorative />
            ) : null
          ) : (
            <ChanceDots
              pYes={pYes}
              was={was}
              band={forecast?.band ?? null}
              calibration={research?.calibration_note ?? null}
              resolvesOn={data.resolvesOn}
            />
          )}
          {card ? <GlossaryChips items={card.glossary} /> : null}
        </div>
      </div>
      {toast ? <Toast message={toast} tone="error" onDismiss={dismissToast} /> : null}
    </div>
  );
}
