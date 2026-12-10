"""Pydantic models for the API contract. Field names mirror apps/web/src/types.ts 1:1 (design/dost/api-contract.md).

Probabilities are integers 0-100. Money is whole rupees. Times are ISO 8601 with +05:30.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Lang = Literal["en", "hi"]
Agent = Literal["bull", "bear", "skeptic", "judge"]
Trust = Literal["verified", "unverified", "rejected", "injection"]
Support = Literal["supported", "reworded", "opinion", "cut"]
ForecastStatus = Literal["open", "resolved_yes", "resolved_no"]
ShockStep = Literal["received", "scan", "verify", "research", "debate", "judge", "risk"]
Bilingual = dict[Lang, str]


class ApiErrorBody(BaseModel):
    detail: str
    code: str


# ---------- market strip ----------

IndexKey = Literal["NIFTY50", "SENSEX", "BANKNIFTY", "INDIAVIX", "USDINR"]
MoodKey = Literal["calm", "mixed", "jumpy"]


class IndexTick(BaseModel):
    key: IndexKey
    label: str
    value: float
    change_pct: float | None = None


class Mood(BaseModel):
    key: MoodKey
    text: Bilingual


class MarketStrip(BaseModel):
    as_of: str
    market_open: bool
    delayed_minutes: int
    stale: bool
    indices: list[IndexTick]
    mood: Mood


# ---------- runs ----------


class Cost(BaseModel):
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    inr: float = 0
    usd: float = 0
    seconds: float = 0
    cache_hit_pct: float = 0


class ModelInfo(BaseModel):
    provider: str
    model: str


class Stage(BaseModel):
    agent: str
    ticker: str | None = None
    started_ms: int
    ms: int
    calls: int
    cached: bool


class RunShock(BaseModel):
    id: str
    title: str
    outcome: Literal["changed", "rejected", "quarantined", "held"]
    stopped_at: ShockStep | None = None
    stocks_rethought: int


class LogLine(BaseModel):
    at: str
    text: str


class Run(BaseModel):
    id: int
    kind: Literal["full", "shock"]
    status: Literal["queued", "running", "done", "failed", "partial"]
    started_at: str
    committed_at: str | None = None
    horizon_weeks: Literal[4] = 4
    resolves_on: str
    stocks_done: int
    stocks_total: int
    cost: Cost = Cost()
    model: ModelInfo
    data_sources: list[str] = []
    stages: list[Stage] | None = None
    shock: RunShock | None = None
    log: list[LogLine] | None = None


# ---------- forecasts + ledger ----------


class ForecastPrev(BaseModel):
    p_yes: int
    band: tuple[int, int]
    version: int
    committed_at: str


class Forecast(BaseModel):
    id: str
    run_id: int
    ticker: str
    name: str
    sector: str
    question: str
    p_yes: int = Field(ge=1, le=99)
    p_raw: int = Field(ge=0, le=100)
    band: tuple[int, int]
    version: int = 1
    reason: str | None = None
    committed_at: str
    status: ForecastStatus = "open"
    resolved_at: str | None = None
    outcome: Literal[0, 1] | None = None
    source_count: int = 0
    price: float
    change_pct: float
    prev: ForecastPrev | None = None


class LedgerVersion(BaseModel):
    version: int
    p_yes: int
    band: tuple[int, int]
    committed_at: str
    reason: str | None = None
    superseded: bool
    source_count: int = 0


class LedgerRow(BaseModel):
    id: str
    ticker: str
    name: str
    question: str
    status: ForecastStatus
    source_count: int
    resolves_on: str
    versions: list[LedgerVersion]


class LedgerSummary(BaseModel):
    run_id: int
    open: int
    resolved: int
    avg_p_yes: float
    next_resolution: str
    brier_live: float | None = None
    revised: int


# ---------- sources, receipts, research ----------


class Source(BaseModel):
    id: str
    kind: Literal["filing", "rbi", "news", "prices", "transcript", "user"]
    title: str
    publisher: str
    domain: str
    url: str | None = None
    published_at: str
    fetched_at: str
    pages: int | None = None
    trust: Trust
    trust_reason: str
    sha256: str


class Passage(BaseModel):
    id: str
    source_id: str
    page: int | None = None
    text: str
    quote: str
    quote_start: int
    quote_end: int


class Receipt(BaseModel):
    label: str
    chip: str
    passage: Passage
    source: Source
    plain: Bilingual
    used_in: int
    is_new: bool | None = None


class Claim(BaseModel):
    id: str
    agent: Literal["bull", "bear", "skeptic", "judge", "research"]
    text: str
    original_text: str | None = None
    support: Support
    support_note: str | None = None
    receipts: list[str] = []


class Excluded(BaseModel):
    trust: Trust
    text: str


class Turn(BaseModel):
    id: str
    agent: Agent
    round: int
    text: str
    claim_ids: list[str] = []
    receipts: list[str] = []
    excluded: list[Excluded] | None = None


class Verdict(BaseModel):
    text: str
    receipts: list[str]
    for_points: list[str]
    against_points: list[str]
    suggested_weight_pct: float
    suggested_weight_reason: str


class SupportSummary(BaseModel):
    total: int
    supported: int
    reworded: int
    opinion: int
    cut: int


class ExcludedItem(BaseModel):
    feed_id: str
    trust: Trust
    title: str
    reason: str


class CalibrationNote(BaseModel):
    bucket: str
    said_mid: int
    happened_pct: float
    n: int


class HoldingRef(BaseModel):
    weight_pct: float
    value: float


class Research(BaseModel):
    ticker: str
    name: str
    sector: str
    price: float
    change_pct: float
    run_id: int
    status: Literal["ready", "running", "failed", "stale"]
    generated_at: str
    findings: list[Claim]
    turns: list[Turn]
    claims: list[Claim]
    verdict: Verdict | None = None
    forecast: Forecast | None = None
    receipts: list[Receipt]
    support: SupportSummary
    excluded_items: list[ExcludedItem] = []
    calibration_note: CalibrationNote
    holding: HoldingRef | None = None


# ---------- feed + market shock ----------


class FeedReason(BaseModel):
    ok: bool | None = None
    text: str


class Injection(BaseModel):
    page: int | None = None
    hidden_text: str
    technique: str
    visible_text: str | None = None


class Burst(BaseModel):
    accounts: int
    window_minutes: int
    per_minute: list[int]


class FileInfo(BaseModel):
    pages: int
    bytes: int


class FeedItem(BaseModel):
    id: str
    received_at: str
    origin: Literal["rss", "exchange", "rbi", "social", "user"]
    title: str
    body_preview: str
    claimed_source: str | None = None
    url: str | None = None
    file_name: str | None = None
    tickers: list[str] = []
    trust: Trust
    trust_reason: str = ""
    reasons: list[FeedReason] = []
    used_in_research: bool = False
    shock_id: str | None = None
    injection: Injection | None = None
    burst: Burst | None = None
    file: FileInfo | None = None


class ShockDiff(BaseModel):
    ticker: str
    name: str
    before: int
    after: int
    band_before: tuple[int, int]
    band_after: tuple[int, int]
    why: str
    receipts: list[str]
    forecast_id: str
    version: int


class WeightChange(BaseModel):
    ticker: str
    from_pct: float
    to_pct: float


class SectorChange(BaseModel):
    name: str
    from_pct: float
    to_pct: float
    limit_pct: float


class ShockPortfolio(BaseModel):
    changes: list[WeightChange]
    sector: list[SectorChange]
    stress_rerun: bool


class Unchanged(BaseModel):
    ticker: str
    p_yes: int


class ShockResult(BaseModel):
    id: str
    status: Literal["running", "done", "failed"]
    outcome: Literal["changed", "rejected", "quarantined", "held"]
    stopped_at: ShockStep | None = None
    item: FeedItem
    diffs: list[ShockDiff] = []
    unchanged: list[Unchanged] = []
    new_receipts: list[Receipt] = []
    judge_text: str | None = None
    portfolio: ShockPortfolio | None = None
    ledger_rows_written: int = 0
    cost: Cost = Cost()
    polite_reply: Bilingual | None = None


# ---------- portfolio ----------


class Holding(BaseModel):
    ticker: str
    name: str
    sector: str
    weight_pct: float
    value: float
    qty: float
    avg_price: float
    last_price: float
    pnl_pct: float
    p_yes: int


class Limit(BaseModel):
    key: Literal["position", "sector", "drawdown"]
    label: str
    current: float
    limit: float
    detail: str
    state: Literal["ok", "near", "breach"]


class SectorWeight(BaseModel):
    name: str
    weight_pct: float


class EquityPoint(BaseModel):
    date: str
    value: float
    nifty: float


class Trade(BaseModel):
    at: str
    ticker: str
    side: Literal["add", "trim"]
    from_pct: float
    to_pct: float
    price: float
    reason: str


class PendingTrade(BaseModel):
    """A paper trade waiting for the close it fills at (portfolio-and-risk.md §4)."""

    at: str
    ticker: str
    name: str
    side: Literal["add", "trim"]
    from_pct: float  # the filled weight it moves from
    to_pct: float  # the target weight
    fill_date: str  # ISO date of the close it fills at
    reason: str


class Portfolio(BaseModel):
    mode: Literal["live"] = "live"
    started_on: str
    day: int
    start_value: float
    value: float
    change_pct: float
    nifty_change_pct: float
    cash_pct: float
    sharpe: float | None = None  # None until 20 trading days: never invent a live Sharpe
    sharpe_ready_in_days: int
    drawdown_pct: float
    peak_value: float
    limits: list[Limit]
    holdings: list[Holding]
    sectors: list[SectorWeight]
    equity: list[EquityPoint]
    trades: list[Trade]
    queued: list[PendingTrade] = Field(default_factory=list)  # trades waiting to fill, newest first


class DrawdownPoint(BaseModel):
    date: str
    pct: float


class Backtest(BaseModel):
    label: Literal["Backtest"] = "Backtest"
    from_: str = Field(alias="from")
    to: str
    cagr_pct: float
    nifty_cagr_pct: float
    sharpe: float
    nifty_sharpe: float
    max_drawdown_pct: float
    worst_month_pct: float
    equity: list[EquityPoint]
    drawdown: list[DrawdownPoint]
    caveat: Bilingual

    model_config = {"populate_by_name": True}


class StressResult(BaseModel):
    key: str
    label: str
    shocks: dict[str, float]
    portfolio_pct: float
    breaches_stop: bool
    worst: list[dict[str, Any]]
    plan: list[WeightChange] | None = None
    plan_text: str | None = None
    after_plan_pct: float | None = None


class CalibrationBucket(BaseModel):
    lo: int
    hi: int | None = None
    said_mid: int
    happened_pct: float
    n: int


class Calibration(BaseModel):
    label: Literal["Backtest"] = "Backtest"
    from_: str = Field(alias="from")
    to: str
    n: int
    brier: float
    brier_baseline: float = 0.25
    skill_pct: float
    buckets: list[CalibrationBucket]
    readout: Bilingual
    caveat: Bilingual
    live_resolves_from: str

    model_config = {"populate_by_name": True}


# ---------- explain ----------


class GlossaryEntry(BaseModel):
    term: str
    meaning: str


class Explain(BaseModel):
    ticker: str
    lang: Lang
    p_yes: int
    forecast_id: str
    version: int
    paragraphs: list[str]
    opposite_line: str
    glossary: list[GlossaryEntry]
    speech_text: str
    speech_lang: Literal["en-IN", "hi-IN"]
    reviewed: bool
    paragraph_receipts: list[list[str]] | None = None
