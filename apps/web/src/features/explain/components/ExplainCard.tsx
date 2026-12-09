import type { ReactNode } from "react";
import { Link } from "react-router";
import GuardrailLine from "@/components/ui/GuardrailLine";
import ReceiptChip from "@/components/ui/ReceiptChip";
import { Icon } from "@/components/ui/Sprite";
import { useLang, type StringKey } from "@/i18n";
import { istShort, num, pct } from "@/lib/format";
import type { Explain, Research } from "@/types";
import { cardBlocks, emphasize, LONG_TEXT_CHARS, type CardBlock, type Highlight, type Shown } from "../text";

interface Props {
  explain: Explain;
  research: Research | null;
  /** What the voice is reading now: a card sentence, the guardrail line, or nothing. */
  highlight: Highlight;
  /** "Hindi is on its way" note above the text, when the English card stands in for the Hindi one. */
  note?: string | null;
  /** The voice player, pinned to the bottom of the card. */
  player: ReactNode;
  onReceipt: (label: string) => void;
}

const LABEL_KEY: Record<CardBlock["label"], StringKey> = {
  business: "explain.business",
  risk: "explain.risk",
  also: "explain.also",
  chance: "explain.chance",
};
const DOT: Record<CardBlock["label"], string> = {
  business: "bg-bull",
  risk: "bg-bear",
  also: "bg-wait",
  chance: "bg-dost",
};
/** Receipts under the first paragraph when the card has no per-paragraph receipts (spec 17 §4). */
const FALLBACK_RECEIPTS = 2;
const CHANGE_DECIMALS = 1;

/** Text size per script: Devanagari needs more leading so its marks are never clipped (spec 18 §3). */
function textClass(lang: Explain["lang"], long: boolean): string {
  if (lang === "hi") return long ? "text-[21px] leading-[35px]" : "text-[22.5px] leading-[37px]";
  return long ? "text-[21px] leading-[31px]" : "text-[23px] leading-[34px]";
}

/** One sentence: a plain span, or the highlighted `<mark>` (background and underline, not colour alone). */
function Sentence({ s, active, children }: { s: Shown; active: boolean; children: ReactNode }) {
  if (!active) return <span data-s={s.index}>{children}</span>;
  return (
    <mark className="hl underline decoration-2 underline-offset-[6px]" aria-current="true" data-s={s.index}>
      {children}
    </mark>
  );
}

/** The opposite line, with "62 in 100" in indigo bold and the opposite half in bold (spec 17 Logic 5). */
function Emphasised({ text }: { text: string }) {
  return (
    <>
      {emphasize(text).map((part, i) =>
        part.style === "chance" ? (
          <b key={i} className="text-dost-deep">
            {part.text}
          </b>
        ) : part.style === "opposite" ? (
          <b key={i}>{part.text}</b>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </>
  );
}

/** Space-joined sentences of one paragraph, each with its `data-s` index. */
function Sentences({ items, active, emphasis }: { items: Shown[]; active: number | null; emphasis: boolean }) {
  return (
    <>
      {items.map((s, k) => (
        <span key={s.index}>
          {k > 0 ? " " : null}
          <Sentence s={s} active={s.index === active}>
            {emphasis ? <Emphasised text={s.text} /> : s.text}
          </Sentence>
        </span>
      ))}
    </>
  );
}

/**
 * The plain-language card (spec 17 §3): the business, the risk and the chance as labelled blocks, the learning
 * line, receipt chips, the voice player, links to the research and the guardrail. API text is rendered as text.
 */
export default function ExplainCard({ explain, research, highlight, note, player, onReceipt }: Props) {
  const { t, lang } = useLang();
  const learning = t("explain.learning");
  const blocks = cardBlocks(explain.paragraphs, explain.opposite_line, learning);
  const chars = explain.paragraphs.join("").length + explain.opposite_line.length + learning.length;
  const text = textClass(explain.lang, chars > LONG_TEXT_CHARS);
  const active = highlight?.kind === "sentence" ? highlight.index : null;
  const guardActive = highlight?.kind === "guardrail";
  const ticker = explain.ticker;
  const forecast = research?.forecast ?? null;
  const chipFor = new Map((research?.receipts ?? []).map((r) => [r.label, r.chip]));

  const receiptsFor = (paragraph: number): string[] => {
    const per = explain.paragraph_receipts;
    if (per) return paragraph < per.length ? per[paragraph] : [];
    return paragraph === 0 ? (research?.verdict?.receipts ?? []).slice(0, FALLBACK_RECEIPTS) : [];
  };

  return (
    <article
      className={`card px-6 py-5 flex flex-col min-h-0 h-full ${explain.lang === "hi" ? "deva" : ""}`}
      aria-label={t("explain.cardAria")}
      lang={explain.lang}
    >
      <div className="flex items-center justify-between gap-3 h-[22px] flex-none">
        <p className="text-[12.5px] font-bold text-muted truncate">
          {research ? (
            <>
              {research.name} · {research.sector} · ₹{num(research.price)}{" "}
              <span className={research.change_pct >= 0 ? "up" : "down"}>
                {research.change_pct >= 0 ? "▲" : "▼"} {pct(Math.abs(research.change_pct), CHANGE_DECIMALS, false)}
              </span>
            </>
          ) : (
            ticker
          )}
        </p>
        <p className="text-[12.5px] font-semibold text-muted num flex items-center gap-2 whitespace-nowrap">
          {explain.lang === "hi" ? (
            explain.reviewed ? (
              <span className="cs cs-ok">
                <Icon id="i-check" className="w-3 h-3" />
                {t("explain.reviewed")}
              </span>
            ) : (
              <span className="cs cs-op">{t("explain.notReviewed")}</span>
            )
          ) : null}
          <span>
            {research ? `${t("explain.run", { n: research.run_id })} · ` : null}
            {t("explain.forecastVersion", { id: explain.forecast_id, v: explain.version })}
            {forecast ? ` · ${istShort(forecast.committed_at, lang)}` : null}
          </span>
        </p>
      </div>

      {note ? (
        <p
          className="mt-2 rounded-lg bg-skep-soft text-skep-deep text-[13px] font-bold px-2.5 py-1 flex-none"
          role="status"
        >
          {note}
        </p>
      ) : null}

      {blocks.map((b, i) => {
        const reading = [...b.sentences, ...b.learning].some((s) => s.index === active);
        const labels = b.paragraph === null ? [] : receiptsFor(b.paragraph).filter((l) => chipFor.has(l));
        return (
          <div key={b.label + String(i)} className={i === 0 ? "mt-3" : "mt-3.5"}>
            <p className="text-[12px] font-extrabold tracking-[.1em] uppercase text-muted flex items-center gap-1.5 h-[22px]">
              <span className={`w-2 h-2 rounded-full ${DOT[b.label]}`} aria-hidden="true" />
              {t(LABEL_KEY[b.label])}
              {reading ? (
                <span className="ml-1 inline-flex items-center gap-1 text-[12px] normal-case tracking-normal font-extrabold text-skep-deep bg-skep-soft rounded-md px-1.5 py-px">
                  <Icon id="i-speaker" className="w-3.5 h-3.5" />
                  {t("explain.nowReading")}
                </span>
              ) : null}
            </p>
            <p className={`${text} font-medium`}>
              <Sentences items={b.sentences} active={active} emphasis={b.label === "chance"} />
            </p>
            {b.learning.length > 0 ? (
              <p className={`${text} font-bold mt-1.5`}>
                <Sentences items={b.learning} active={active} emphasis={false} />
              </p>
            ) : null}
            {labels.length > 0 ? (
              <p className="mt-1.5 flex items-center gap-2">
                <span className="why">{t("explain.receipts")}</span>
                {labels.map((l) => (
                  <ReceiptChip key={l} label={l} chip={chipFor.get(l) ?? l} onOpen={onReceipt} />
                ))}
              </p>
            ) : null}
          </div>
        );
      })}

      {player}

      <div className="mt-3 flex items-center gap-3 flex-none h-[50px]">
        <Link
          to={`/research/${ticker}?tab=team`}
          className="btn-sec h-[44px] px-3.5 text-[14.5px] flex items-center gap-2 flex-none"
        >
          <Icon id="i-doc" className="w-4 h-4" />
          {t("explain.seeReceipts")}
        </Link>
        <Link
          to={`/research/${ticker}?tab=team#debate`}
          className="btn-ghost h-[44px] px-2 text-[14.5px] flex items-center gap-1.5 flex-none"
        >
          {t("explain.seeDebate")}
          <Icon id="i-arrow" className="w-4 h-4" />
        </Link>
        <div className="ml-auto max-w-[300px]" aria-current={guardActive ? "true" : undefined}>
          <GuardrailLine
            className={guardActive ? "rounded-lg bg-[#FFE29A] px-1.5 py-1 underline decoration-2 !text-ink" : ""}
          />
        </div>
      </div>
    </article>
  );
}
