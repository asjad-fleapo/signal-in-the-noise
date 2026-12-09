"""Test doubles for the LLM layer. No test reaches a real model: use the `fake_llm` fixture.

    def test_bull(fake_llm: FakeProvider) -> None:
        fake_llm.script("bull", BullCase(points=["..."]))          # what the "bull" agent answers next
        out = asyncio.run(llm.call("bull", "cheap", SYS, "...", BullCase, run_id=1))
        assert fake_llm.requests[0].system == SYS                    # every request is recorded

A scripted reply is a model or dict (returned as JSON), a raw string (sent as-is: use it for invalid
JSON), `Reply(...)` for a stop reason, usage or delay, or `Raise(exc)` to make the call fail.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict, deque
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.providers import ProviderRequest, ProviderResult, Stop, Usage

DEFAULT_USAGE = Usage(input_tokens=1000, output_tokens=200)


@dataclass(frozen=True)
class Reply:
    """A scripted provider answer with full control over the result."""

    output: BaseModel | dict[str, object] | str
    stop: Stop = "ok"
    usage: Usage = DEFAULT_USAGE
    delay_s: float = 0.0


@dataclass(frozen=True)
class Raise:
    """Make the next call for this agent raise `exc` (e.g. `LLMTimeout()`, `LLMUnavailable()`)."""

    exc: Exception


Scripted = BaseModel | dict[str, object] | str | Reply | Raise


def _text(output: BaseModel | dict[str, object] | str) -> str:
    if isinstance(output, BaseModel):
        return output.model_dump_json(by_alias=True)
    if isinstance(output, dict):
        return json.dumps(output, ensure_ascii=False)
    return output


class FakeProvider:
    """A `Provider` that answers from per-agent scripts and records every request it gets."""

    name = "fake"

    def __init__(self) -> None:
        self.scripts: dict[str, deque[Scripted]] = defaultdict(deque)
        self.requests: list[ProviderRequest] = []

    def script(self, agent: str, *replies: Scripted) -> FakeProvider:
        """Queue replies for `agent`, answered in order."""
        self.scripts[agent].extend(replies)
        return self

    def calls_for(self, agent: str) -> list[ProviderRequest]:
        """The requests `agent` made, in order."""
        return [r for r in self.requests if r.agent == agent]

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        """Answer with the next scripted reply for `request.agent`."""
        self.requests.append(request)
        queue = self.scripts[request.agent]
        if not queue:
            raise AssertionError(f"FakeProvider: no scripted reply left for agent {request.agent!r}")
        item = queue.popleft()
        if isinstance(item, Raise):
            raise item.exc
        reply = item if isinstance(item, Reply) else Reply(item)
        if reply.delay_s:
            await asyncio.sleep(reply.delay_s)
        return ProviderResult(text=_text(reply.output), stop=reply.stop, usage=reply.usage)
