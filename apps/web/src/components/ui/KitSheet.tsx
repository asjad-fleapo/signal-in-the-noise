import { useState, type ReactNode } from "react";
import { useLang } from "@/i18n";
import { kit } from "@/i18n/labels";
import type { Agent, Claim, Receipt, Support, Trust, Turn } from "@/types";
import AgentAvatar from "./AgentAvatar";
import BacktestTag, { LiveTag, PaperTag } from "./BacktestTag";
import ChanceCard from "./ChanceCard";
import ChatBubble from "./ChatBubble";
import CheckLine from "./CheckLine";
import DotGrid, { DotChange } from "./DotGrid";
import GuardrailLine from "./GuardrailLine";
import Meter from "./Meter";
import Modal from "./Modal";
import ReceiptChip from "./ReceiptChip";
import Sheet from "./Sheet";
import SupportBadge from "./SupportBadge";
import TrustBadge from "./TrustBadge";

// Specimens for the reference sheet only (spec 00 frame). Screens get real values from the API.
function receipt(label: string, chip: string, title: string, page: number, quote: string, isNew = false): Receipt {
  return {
    label,
    chip,
    is_new: isNew,
    used_in: 1,
    plain: { en: quote, hi: quote },
    passage: { id: `${label}:p${page}`, source_id: label, page, text: quote, quote, quote_start: 0, quote_end: 0 },
    source: {
      id: label,
      kind: "filing",
      title,
      publisher: "NSE filing",
      domain: "nseindia.com",
      url: null,
      published_at: "2026-10-18T00:00:00Z",
      fetched_at: "2026-12-09T00:00:00Z",
      pages: null,
      trust: "verified",
      trust_reason: "",
      sha256: "",
    },
  };
}

const RECEIPTS: Receipt[] = [
  receipt("S1", "Q2 results, p.4", "HDFC Bank, Q2 FY27 results", 4, "Net interest margin stood at 3.46%."),
  receipt("S4", "Business news, 8 Dec", "Private bank deposits", 1, "Deposits grew faster than loans."),
  receipt("S7", "RBI press release", "RBI policy statement", 2, "The repo rate is unchanged.", true),
];

function claim(id: string, agent: Agent, support: Support, original: string | null = null): Claim {
  const receipts = support === "supported" || support === "reworded" ? ["S1"] : [];
  return { id, agent, text: "", original_text: original, support, support_note: null, receipts };
}

const CLAIMS: Claim[] = [
  claim("c1", "bull", "supported"),
  claim("c2", "bull", "reworded", "deposits are finally catching up"),
];

function turn(id: string, agent: Agent, text: string, claimIds: string[] = [], receipts: string[] = []): Turn {
  return { id, agent, round: 1, text, claim_ids: claimIds, receipts };
}

const TURNS = {
  bull: turn(
    "t1",
    "bull",
    "Margins are rising (3.40% → 3.46%) and bad loans are falling. Across private banks, deposits outpaced loans.",
    ["c1", "c2"],
    ["S1", "S4"],
  ),
  bear: turn("t2", "bear", "Margin gain is just 6 basis points. If RBI turns hawkish, funding costs rise first."),
  skeptic: turn("t3", "skeptic", ""),
  judge: turn("t4", "judge", "Modest edge. Rate risk is the main threat."),
};

const TRUSTS: Trust[] = ["verified", "unverified", "rejected", "injection"];
const SUPPORTS: Support[] = ["supported", "reworded", "opinion", "cut"];
const AGENTS: Agent[] = ["bull", "bear", "skeptic", "judge"];

/** A labelled specimen block: the component's file name, then the specimen in a card. */
function Specimen({ name, className = "", children }: { name: string; className?: string; children: ReactNode }) {
  return (
    <section className={className} aria-label={name}>
      <h2 className="font-mono text-[11px] font-extrabold tracking-[.04em] text-muted mb-1.5">{name}</h2>
      {children}
    </section>
  );
}

/** Every shared UI piece on one page (spec 00 frame), for eyeballing and keyboard checks at /kit. */
export default function KitSheet() {
  const { lang } = useLang();
  const [receiptOpen, setReceiptOpen] = useState<string | null>(null);
  const [bottomOpen, setBottomOpen] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const open = RECEIPTS.find((r) => r.label === receiptOpen);

  return (
    <div className="h-full overflow-y-auto pr-2 pb-6">
      <h1 className="text-[28px] font-extrabold tracking-tight">{kit("kitTitle", lang)}</h1>
      <p className="text-muted text-[14px] mt-1">{kit("kitIntro", lang)}</p>

      <div className="mt-5 grid grid-cols-3 gap-5 content-start">
        <Specimen name="ReceiptChip · ui/ReceiptChip.tsx">
          <div className="card p-4 space-y-3">
            <div className="flex flex-wrap gap-2 items-center">
              <span className="why uppercase">{kit("why", lang)}</span>
              {RECEIPTS.slice(0, 2).map((r) => (
                <ReceiptChip
                  key={r.label}
                  label={r.label}
                  chip={r.chip}
                  active={receiptOpen === r.label}
                  onOpen={setReceiptOpen}
                />
              ))}
            </div>
            <div className="flex flex-wrap gap-2 items-center">
              {RECEIPTS.map((r) => (
                <ReceiptChip
                  key={r.label}
                  label={r.label}
                  chip={r.chip}
                  size="lg"
                  isNew={r.is_new}
                  active={receiptOpen === r.label}
                  onOpen={setReceiptOpen}
                />
              ))}
            </div>
          </div>
        </Specimen>

        <Specimen name="TrustBadge · ui/TrustBadge.tsx">
          <ul className="card p-4 space-y-2.5">
            {TRUSTS.map((t) => (
              <li key={t}>
                <TrustBadge trust={t} />
              </li>
            ))}
          </ul>
        </Specimen>

        <Specimen name="SupportBadge · BacktestTag · ui/SupportBadge.tsx">
          <div className="card p-4 space-y-2">
            <ul className="flex flex-wrap gap-2">
              {SUPPORTS.map((s) => (
                <li key={s}>
                  <SupportBadge support={s} />
                </li>
              ))}
            </ul>
            <p className="pt-1 flex items-center gap-2">
              <BacktestTag />
              <LiveTag />
              <PaperTag />
            </p>
          </div>
        </Specimen>

        <Specimen name="ChanceCard + DotGrid · ui/ChanceCard.tsx, ui/DotGrid.tsx" className="col-span-2">
          <div className="flex gap-5 items-start">
            <div className="flex-1">
              <ChanceCard
                p={62}
                band={[55, 68]}
                calibration={{ bucket: "60–65", said_mid: 62, happened_pct: 58, n: 212 }}
              />
            </div>
            <div className="card p-4 flex gap-5">
              {[
                [54, 62],
                [49, 47],
              ].map(([now, was]) => (
                <div key={now} className="text-center">
                  <DotGrid p={now} was={was} size={9} gap={3} />
                  <DotChange was={was} now={now} className="mt-1.5" />
                </div>
              ))}
            </div>
          </div>
        </Specimen>

        <Specimen name="AgentAvatar · ui/AgentAvatar.tsx">
          <ul className="card p-4 grid grid-cols-2 gap-3">
            {AGENTS.map((a) => (
              <li key={a}>
                <AgentAvatar agent={a} size={40} labelled />
              </li>
            ))}
          </ul>
        </Specimen>

        <Specimen name="ChatBubble · ui/ChatBubble.tsx" className="col-span-2">
          <div className="card p-4 grid grid-cols-2 gap-4">
            <ChatBubble
              turn={TURNS.bull}
              claims={CLAIMS}
              receipts={RECEIPTS}
              activeReceipt={receiptOpen}
              onReceipt={setReceiptOpen}
            />
            <div className="space-y-3">
              <ChatBubble turn={TURNS.bear} claims={CLAIMS} receipts={RECEIPTS} />
              <ChatBubble turn={TURNS.skeptic} claims={CLAIMS} receipts={RECEIPTS} typing />
              <ChatBubble turn={TURNS.judge} claims={CLAIMS} receipts={RECEIPTS} />
            </div>
          </div>
        </Specimen>

        <Specimen name="Meter · ui/Meter.tsx">
          <div className="card p-4 space-y-4">
            <Meter label={kit("kitPosition", lang)} detail="RELIANCE" current={9.2} limit={10} state="near" />
            <Meter label={kit("kitSector", lang)} detail="Banking" current={21} limit={30} state="ok" />
            <Meter label={kit("kitDip", lang)} current={-8.4} limit={-8} state="breach" />
            <GuardrailLine />
          </div>
        </Specimen>

        <Specimen name="CheckLine · ui/CheckLine.tsx">
          <div className="card p-4">
            <CheckLine state="ok" detail="found">
              RBI website
            </CheckLine>
            <CheckLine state="pending">3 news outlets</CheckLine>
            <CheckLine state="fail">Matching press release</CheckLine>
            <CheckLine state="warn">Hidden instructions</CheckLine>
          </div>
        </Specimen>

        <Specimen name="Sheet · Modal · GuardrailLine">
          <div className="card p-4 space-y-3">
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-sec h-11 px-4" onClick={() => setBottomOpen(true)}>
                {kit("kitOpenBottom", lang)}
              </button>
              <button type="button" className="btn-pri h-11 px-4" onClick={() => setModalOpen(true)}>
                {kit("kitOpenModal", lang)}
              </button>
            </div>
            <GuardrailLine variant="full" />
          </div>
        </Specimen>
      </div>

      <Sheet
        open={open !== undefined}
        onClose={() => setReceiptOpen(null)}
        kicker={open ? kit("kitReceiptKicker", lang, { label: open.label }) : undefined}
        title={open?.source.title ?? ""}
      >
        {open && (
          <>
            <p className="text-[12px] text-muted">
              {open.source.publisher} · {open.chip}
            </p>
            <p className="mt-3 text-[14px] leading-relaxed">
              “<mark className="hl">{open.passage.quote}</mark>”
            </p>
          </>
        )}
      </Sheet>
      <Sheet open={bottomOpen} onClose={() => setBottomOpen(false)} side="bottom" title={kit("kitModalTitle", lang)}>
        <p className="text-[14px]">{kit("kitModalBody", lang)}</p>
      </Sheet>
      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={kit("kitModalTitle", lang)}>
        <p className="text-[14px]">{kit("kitModalBody", lang)}</p>
        <div className="mt-4 flex justify-end">
          <button type="button" className="btn-pri h-11 px-4" onClick={() => setModalOpen(false)}>
            {kit("close", lang)}
          </button>
        </div>
      </Modal>
    </div>
  );
}
