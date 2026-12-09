"""Citation test fixtures: an HDFC Bank-style pack (filing, sector news, RBI and one unverified blog)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.citations.verifier import Pack
from app.domain.models import Source

PACK_FILE = Path(__file__).with_name("hdfc_pack.json")

NIM = "src_hdfcbank_q2fy27:p4:c2"
PROFIT = "src_hdfcbank_q2fy27:p5:c1"
SECTOR = "src_news_bs_2026_12_08_a1f3:p0:c1"
RBI = "src_rbi_policy_2026_12_04:p0:c1"
BLOG = "src_news_blog_2026_12_07_9e1d:p0:c1"


@dataclass(frozen=True)
class Raw:
    """A claim as the verifier may receive it, including malformed ones the agents' strict schema rejects."""

    text: str
    kind: str
    passage_ids: Sequence[str] = ()
    quote: str | None = None


def load_pack() -> Pack:
    """The fixture pack, built the way the orchestrator builds one from the source store."""
    data = json.loads(PACK_FILE.read_text(encoding="utf-8"))
    return Pack.build(data["passages"], [Source.model_validate(s) for s in data["sources"]], data["entity_names"])
