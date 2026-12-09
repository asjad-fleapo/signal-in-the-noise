"""Test doubles for whole runs: a fake model that answers every agent from the passages in its own prompt.

`DeskFake` reads the nonce-wrapped passages and the JSON sections out of each request and builds a valid,
citable answer: facts quote the first words of a passage exactly, the Verifier supports what it is shown,
and the Judge cites the claims it was given. So the real scanner, verifier, publisher, calibration and
ledger all run on bundled fixtures with no network and no model. Scripted replies (`script(...)`) still
win, and `fail` makes every call about a ticker raise.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.agents import pack as packs
from app.data import prices
from app.data.fetch import FetchResult, file_key
from app.llm.providers import ProviderRequest, ProviderResult
from app.portfolio import book
from app.services import portfolio as portfolio_service
from app.services import runs as runs_service
from tests.fakes import DEFAULT_USAGE, FakeProvider

DOC = re.compile(r'<doc-[0-9a-f]+ id="([^"]+)" kind="[^"]*" date="[^"]*">(.*?)</doc-[0-9a-f]+>', re.DOTALL)
STOCK = re.compile(r"^Stock: (\S+)$", re.MULTILINE)
QUOTE_WORDS = 8


def section(user: str, name: str) -> Any:
    """The JSON inside `<name>...</name>` of a user message, or None."""
    found = re.search(rf"<{name}>\n(.*?)\n</{name}>", user, re.DOTALL)
    return json.loads(found.group(1)) if found else None


def docs(user: str) -> list[tuple[str, str]]:
    """(passage id, text) of every wrapped passage in a user message."""
    return [(m.group(1), m.group(2)) for m in DOC.finditer(user)]


def quotes(text: str) -> Iterator[str]:
    """Short exact word runs from a passage, safe to quote (nothing the wrapper escapes)."""
    words = text.split()
    for start in range(0, max(len(words) - QUOTE_WORDS, 0) + 1, QUOTE_WORDS):
        run = " ".join(words[start : start + QUOTE_WORDS])
        if run and "&" not in run and run in text:
            yield run


def facts(user: str, n: int) -> list[dict[str, Any]]:
    """Up to `n` fact claims, one quote each, spread across the passages."""
    out: list[dict[str, Any]] = []
    pools = [(pid, list(quotes(text))) for pid, text in docs(user)]
    depth = 0
    while len(out) < n and any(depth < len(q) for _, q in pools):
        for pid, qs in pools:
            if depth < len(qs) and len(out) < n:
                out.append({"text": qs[depth], "kind": "fact", "passage_ids": [pid], "quote": qs[depth]})
        depth += 1
    return out


@dataclass
class DeskFake(FakeProvider):
    """A FakeProvider that answers every agent of the desk from its prompt."""

    p_bull: int = 60
    p_bear: int = 48
    p_raw: int = 62
    fail: dict[str, Exception] = field(default_factory=dict)
    verdicts: Mapping[str, str] = field(default_factory=dict)  # claim ref prefix -> forced Verifier verdict
    hooks: list[Callable[[ProviderRequest], None]] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__()

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        if self.scripts[request.agent]:
            return await super().complete(request)
        self.requests.append(request)
        user = request.messages[0].content
        for hook in self.hooks:
            hook(request)
        found = STOCK.search(user)
        if found and found.group(1) in self.fail:
            raise self.fail[found.group(1)]
        answer = getattr(self, f"_{request.agent}")(user, request.schema.__name__)
        return ProviderResult(text=json.dumps(answer), stop="ok", usage=DEFAULT_USAGE)

    def _research(self, user: str, _: str) -> dict[str, Any]:
        return {"findings": facts(user, 5), "suspicious": []}

    def _turn(self, user: str, schema: str, p: int) -> dict[str, Any]:
        claims = facts(user, 2)[-1:] if schema == "RebuttalOut" else facts(user, 2)
        text = " ".join(f"{c['text']} [p:{c['passage_ids'][0]}]." for c in claims) or "No case."
        return {"text": text, "claims": claims, "p_estimate": p, "suspicious": []}

    def _bull(self, user: str, schema: str) -> dict[str, Any]:
        return self._turn(user, schema, self.p_bull)

    def _bear(self, user: str, schema: str) -> dict[str, Any]:
        return self._turn(user, schema, self.p_bear)

    def _skeptic(self, user: str, _: str) -> dict[str, Any]:
        return {
            "text": "Both sides lean on the same quarter.",
            "claims": [{"text": "The gain may be sector-wide.", "kind": "opinion", "passage_ids": [], "quote": None}],
            "discount": [{"claim_ref": "bull#1", "reason": "Sector-wide, not company-specific."}],
            "excluded_seen": 0,
            "suspicious": [],
        }

    def _verifier(self, user: str, _: str) -> dict[str, Any]:
        checks = []
        for claim in section(user, "claims") or []:
            forced = next((v for prefix, v in self.verdicts.items() if claim["ref"].startswith(prefix)), None)
            if claim["kind"] == "opinion":
                checks.append({"ref": claim["ref"], "verdict": "opinion"})
            elif forced == "cut":
                checks.append({"ref": claim["ref"], "verdict": "cut", "note": "not in the source"})
            else:
                pid = claim["passages"][0]
                checks.append({"ref": claim["ref"], "verdict": "supported", "quote": claim["text"], "passage_id": pid})
        return {"checks": checks, "suspicious": []}

    def _judge(self, user: str, _: str) -> dict[str, Any]:
        claims = section(user, "claims") or []
        return {
            "p_raw": self.p_raw,
            "text": "The checked claims lean slightly positive, but one quarter is thin evidence.",
            "for_points": ["Results were steady.", "Margins held."],
            "against_points": ["One quarter only.", "The sector may drive it."],
            "cited_claim_ids": [c["id"] for c in claims[:3]],
            "main_risk": "A sector-wide fall.",
            "suspicious": [],
        }


def no_rbi() -> FetchResult:
    """An RBI fetcher with nothing (keeps packs to the stock's own documents)."""
    return FetchResult([], from_fixture=True)


OFFLINE_NO_RBI = packs.Fetchers(filings=packs.OFFLINE.filings, news=packs.OFFLINE.news, rbi=no_rbi)


def fixture_closes(tickers: Sequence[str]) -> dict[str, list[prices.Close]]:
    """The paper book's closes from the bundled snapshots (no yfinance)."""
    return {k: prices.load_fixture_closes(file_key(k)) for k in {*tickers, book.BENCHMARK}}


def go_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """No live prices, fetchers or book closes: bundled snapshots everywhere, fresh run state."""

    def no_download(_symbols: Sequence[str]) -> dict[str, list[prices.Close]]:
        raise RuntimeError("offline test")

    monkeypatch.setattr(prices, "download_history", no_download)
    monkeypatch.setattr(packs, "LIVE", packs.OFFLINE)
    monkeypatch.setattr(portfolio_service, "load_closes", fixture_closes)
    runs_service.reset()
