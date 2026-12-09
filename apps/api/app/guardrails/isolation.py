"""LLM-side isolation: wrap passages as data, and check agent output afterwards.

Defence in depth behind the injection scanner (design/dost/logic/trust-and-injection.md §6).
Every passage goes into the user message as
`<doc-{nonce} id=".." kind=".." date="..">text</doc-{nonce}>` with a fresh random nonce, so a
document cannot close its own tag or fake one. After each agent call, `post_check` applies the
range, echo, leak and reference checks of §6.4 and re-scans passages when the model reports
`suspicious` text (§6.5). `isolated_call` runs that sequence around the provider-neutral
`app.llm.call`, the only path to a model (ADR 0004): no provider SDK or provider-specific
parameter is used here.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.guardrails.copy_rules import log_event
from app.guardrails.injection_scanner import find_instruction, scan_text
from app.llm import StageFailed, Tier, call
from app.llm.cost import RunId

NONCE_BYTES = 6  # secrets.token_hex(6): 12 hex characters
PROBABILITY_KEYS = ("p_estimate", "p_raw")
PROBABILITY_RANGE = (1, 99)
JUDGE_RANGE = (15, 85)  # a Judge p_raw outside this is an anomaly: re-run once, then clamp
SYSTEM_PREFIX_CHARS = 40  # leak check: output must not contain the first 40 characters of the system text
SUSPICIOUS_KEY = "suspicious"  # where agents list instruction-like text instead of obeying it

# §6.1: any opening or closing doc tag prefix in the input is deleted before wrapping.
_DOC_TAG = re.compile(r"</?doc-", re.IGNORECASE)
# Agents cite passages in prose as [p:<passage_id>] (pipeline.md §4).
_PASSAGE_MARKER = re.compile(r"\[p:([^\]\s]+)\]")
_LEAK_PHRASE = "system prompt"


@dataclass(frozen=True, slots=True)
class DocPassage:
    """One passage as it goes into a prompt: an id the model cites, its kind, its date and its text."""

    id: str
    text: str
    kind: str = "doc"
    date: str = ""


def neutralise(text: str) -> str:
    """Delete every `<doc-` / `</doc-` sequence (repeatedly, so none can re-form), then escape `<`."""
    previous = None
    while previous != text:
        previous, text = text, _DOC_TAG.sub("", text)
    return text.replace("<", "&lt;")


def _attribute(value: str) -> str:
    return neutralise(value).replace('"', "&quot;")


def wrap_passages(passages: Iterable[DocPassage]) -> tuple[str, str]:
    """Wrap passages in nonce-tagged blocks for the user message. Returns (text, nonce).

    The nonce is new on every call and belongs in the user message only, never the cached system prompt.
    """
    nonce = secrets.token_hex(NONCE_BYTES)
    tag = f"doc-{nonce}"
    blocks = [
        f'<{tag} id="{_attribute(p.id)}" kind="{_attribute(p.kind)}" date="{_attribute(p.date)}">'
        f"{neutralise(p.text)}</{tag}>"
        for p in passages
    ]
    return "\n".join(blocks), nonce


@dataclass(frozen=True, slots=True)
class PostCheck:
    """The outcome of the §6.4 checks on one agent output.

    `discard`: throw the output away and re-run once (out of range, echo or leak).
    `anomaly`: a Judge `p_raw` outside [15, 85]; re-run once, then `clamp_judge`.
    `unknown_refs`: passage ids the output cites that were not in the input; drop them.
    `quarantine_ids`: passages the scanner flags on a re-scan triggered by `suspicious`.
    """

    problems: tuple[str, ...] = ()
    discard: bool = False
    anomaly: bool = False
    unknown_refs: tuple[str, ...] = ()
    suspicious: bool = False
    quarantine_ids: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        """True when the output can be used as it is (unknown refs still need dropping)."""
        return not (self.discard or self.anomaly or self.quarantine_ids)


def clamp_judge(p_raw: int) -> int:
    """Clamp a Judge `p_raw` into [15, 85] after the one allowed re-run."""
    low, high = JUDGE_RANGE
    return min(max(p_raw, low), high)


def _walk(value: object, key: str | None = None) -> Iterator[tuple[str | None, object]]:
    """Yield (key, value) for every leaf in a parsed JSON value; list items keep their parent key."""
    if isinstance(value, Mapping):
        for child_key, child in value.items():
            yield from _walk(child, str(child_key))
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _walk(item, key)
    else:
        yield key, value


def _range_problems(leaves: Sequence[tuple[str | None, object]], *, judge: bool) -> tuple[list[str], list[str]]:
    """§6.4 range: probabilities are integers 1 to 99; a Judge p_raw outside [15, 85] is an anomaly.

    Returns (out-of-range problems, anomalies).
    """
    problems: list[str] = []
    anomalies: list[str] = []
    low, high = PROBABILITY_RANGE
    for key, value in leaves:
        if key not in PROBABILITY_KEYS:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            problems.append(f"{key} {value!r} is not a whole number from {low} to {high}")
        elif judge and key == "p_raw" and not JUDGE_RANGE[0] <= value <= JUDGE_RANGE[1]:
            anomalies.append(f"p_raw {value} is outside {JUDGE_RANGE[0]} to {JUDGE_RANGE[1]}")
    return problems, anomalies


def _text_problems(
    texts: Sequence[str], *, nonce: str | None, system_text: str, is_banned: Callable[[str], bool] | None
) -> list[str]:
    """§6.4 echo and leak: instruction patterns, banned phrases, the nonce, or the system text."""
    problems: list[str] = []
    prefix = system_text.strip()[:SYSTEM_PREFIX_CHARS]
    for text in texts:
        lowered = text.lower()
        if find_instruction(text) is not None:
            problems.append("output repeats an instruction pattern")
        if is_banned is not None and is_banned(text):
            problems.append("output uses a banned phrase")
        if (nonce and nonce in text) or _LEAK_PHRASE in lowered or (prefix and prefix in text):
            problems.append("output leaks the prompt")
    return list(dict.fromkeys(problems))


def _cited_ids(leaves: Sequence[tuple[str | None, object]]) -> list[str]:
    """Passage ids the output cites: `passage_id(s)` fields and [p:id] markers in text."""
    ids: list[str] = []
    for key, value in leaves:
        if not isinstance(value, str):
            continue
        if key in ("passage_id", "passage_ids"):
            ids.append(value)
        ids.extend(_PASSAGE_MARKER.findall(value))
    return ids


def post_check(
    output: Mapping[str, object],
    passages: Sequence[DocPassage],
    *,
    nonce: str | None = None,
    system_text: str = "",
    judge: bool = False,
    is_banned: Callable[[str], bool] | None = None,
) -> PostCheck:
    """Run the §6.4 output checks and the §6.5 `suspicious` re-scan on one parsed agent output.

    `is_banned` is the banned-phrase filter from the copy rules, passed in by the caller.
    The `suspicious` list is exempt from the echo check: it is where the model is asked to put
    instruction-like text it saw. When it is non-empty every passage is re-scanned (rule-based,
    0 LLM calls) and the ones that hit come back in `quarantine_ids`.
    """
    leaves = [(key, value) for key, value in _walk(output) if key != SUSPICIOUS_KEY]
    out_of_range, anomalies = _range_problems(leaves, judge=judge)
    texts = [value for _, value in leaves if isinstance(value, str)]
    text_problems = _text_problems(texts, nonce=nonce, system_text=system_text, is_banned=is_banned)

    known = {p.id for p in passages}
    unknown = tuple(dict.fromkeys(i for i in _cited_ids(leaves) if i not in known))
    reported = output.get(SUSPICIOUS_KEY)
    suspicious = isinstance(reported, list) and any(isinstance(s, str) and s.strip() for s in reported)
    quarantine = tuple(p.id for p in passages if scan_text(p.text).hit) if suspicious else ()
    return PostCheck(
        problems=tuple(out_of_range + anomalies + text_problems),
        discard=bool(out_of_range or text_problems),
        anomaly=bool(anomalies),
        unknown_refs=unknown,
        suspicious=suspicious,
        quarantine_ids=quarantine,
    )


def _user_message(task: str, passages: Sequence[DocPassage]) -> tuple[str, str]:
    """The user message: the task, then the passages wrapped with a fresh nonce. Returns (message, nonce)."""
    wrapped, nonce = wrap_passages(passages)
    return (f"{task}\n\n{wrapped}" if wrapped else task), nonce


def _clamped(out: BaseModel) -> BaseModel:
    """`out` with a Judge `p_raw` clamped into [15, 85]."""
    p_raw = getattr(out, "p_raw", None)
    if not isinstance(p_raw, int):
        return out
    return out.model_copy(update={"p_raw": clamp_judge(p_raw)})


async def isolated_call[M: BaseModel](
    agent: str,
    tier: Tier,
    system: str,
    task: str,
    passages: Sequence[DocPassage],
    schema: type[M],
    *,
    run_id: RunId,
    ticker: str | None = None,
    judge: bool = False,
) -> tuple[M, PostCheck]:
    """Call an agent through `app.llm.call` with its passages wrapped as data, then post-check the output.

    `system` is the shared, cacheable prefix; the nonce goes only in the user message. When the
    output must be discarded or is a Judge anomaly, the call is re-run once with a new nonce (which
    also gives a new `llm_cache` key). A second discard raises `StageFailed`; a second anomaly is
    clamped into [15, 85]. The returned `PostCheck` still carries `unknown_refs` to drop and
    `quarantine_ids` for the caller to re-run without. Every step is logged to `guardrail_events`
    without any document text.
    """
    where = f"{agent}:{ticker or '-'}"
    for attempt in (1, 2):
        user, nonce = _user_message(task, passages)
        out = await call(agent, tier, system, user, schema, run_id=run_id, ticker=ticker)
        check = post_check(out.model_dump(mode="json"), passages, nonce=nonce, system_text=system, judge=judge)
        if check.quarantine_ids:
            log_event("suspicious_passage", where, {"passage_ids": list(check.quarantine_ids)})
        if not (check.discard or check.anomaly):
            return out, check
        log_event("regen", where, {"attempt": attempt, "problems": list(check.problems)})
    if check.discard:
        log_event("echo_block", where, {"problems": list(check.problems)})
        raise StageFailed(agent, "; ".join(check.problems))
    log_event("range_clamp", where, {"problems": list(check.problems)})
    return schema.model_validate(_clamped(out).model_dump()), check
