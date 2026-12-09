/** A `SourceView` shaped like the HDFC Bank filing in spec 06: 18 pages, S1 on page 4, S2 on page 7. */
import type { SourceView } from "@/types";

export const SHA = "9f2c41e70123456789abcdef0123456789abcdef0123456789abcdefb3a0d85c";

export const S1_QUOTE =
  "Net interest margin stood at 3.46% on total assets, compared with 3.40% in the previous quarter.";
const P4_CITED = `${S1_QUOTE} On interest-earning assets, the core net interest margin was 3.63%.`;
export const S2_QUOTE = "Gross non-performing assets were at 1.29% of gross advances, versus 1.33% at 30 June 2026.";
const P7_CITED = `${S2_QUOTE} Net non-performing assets were at 0.41% of net advances.`;

const plain = (text: string, kind: "heading" | "para" = "para") => ({ passage_id: null, kind, text, cited: false });

export function sourceView(over: Partial<SourceView> = {}): SourceView {
  return {
    source: {
      id: "src_hdfcbank_q2fy27",
      kind: "filing",
      title: "HDFC Bank, Q2 FY27 results",
      publisher: "HDFC Bank Ltd, via NSE filings",
      domain: "nseindia.com",
      url: "https://www.nseindia.com/companies-listing/hdfcbank-q2fy27.pdf",
      published_at: "2026-10-18",
      fetched_at: "2026-12-09T09:54:00Z", // 15:24 IST
      pages: 18,
      trust: "verified",
      trust_reason: "official source. It came straight from the exchange's filing page.",
      sha256: SHA,
    },
    pages: [
      { page: 3, blocks: [plain("Page three text.")] },
      {
        page: 4,
        blocks: [
          plain("Net interest income and margin", "heading"),
          plain("Net interest income grew to ₹32,410 crore."),
          {
            passage_id: "src_hdfcbank_q2fy27:p4:c2",
            kind: "para",
            text: P4_CITED,
            cited: true,
            quote_start: 0,
            quote_end: S1_QUOTE.length,
            labels: ["S1"],
          },
        ],
      },
      { page: 5, blocks: [plain("Page five text.")] },
      {
        page: 7,
        blocks: [
          plain("Asset quality", "heading"),
          {
            passage_id: "src_hdfcbank_q2fy27:p7:c1",
            kind: "para",
            text: P7_CITED,
            cited: true,
            quote_start: 0,
            quote_end: S2_QUOTE.length,
            labels: ["S2"],
          },
        ],
      },
      { page: 8, blocks: [plain("Page eight text.")] },
    ],
    used_in: [
      {
        ticker: "HDFCBANK",
        claim_id: "c_01",
        claim_text: "Net interest margin rose.",
        support: "supported",
        label: "S1",
        agent: "research",
      },
      {
        ticker: "HDFCBANK",
        claim_id: "c_05",
        claim_text: "Margins are rising.",
        support: "supported",
        label: "S1",
        agent: "bull",
      },
      {
        ticker: "HDFCBANK",
        claim_id: "c_07",
        claim_text: "Just 6 basis points.",
        support: "supported",
        label: "S1",
        agent: "bear",
      },
      {
        ticker: "HDFCBANK",
        claim_id: "c_08",
        claim_text: "Bad loans fell to 1.29%.",
        support: "supported",
        label: "S2",
        agent: "skeptic",
      },
      {
        ticker: "HDFCBANK",
        claim_id: "c_09",
        claim_text: "Asset quality held.",
        support: "supported",
        label: "S2",
        agent: "judge",
      },
    ],
    support: { total: 5, supported: 5, reworded: 0, opinion: 0, cut: 0 },
    ...over,
  };
}
