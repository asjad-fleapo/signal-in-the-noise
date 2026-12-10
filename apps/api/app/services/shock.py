"""The Market Shock use cases behind POST /api/shock, GET /api/shock/{id}/events and GET /api/shock/{id}.

Composes `app.shock` (rows, presets, steps, runner, replay), owns the transactions and maps failures to
the contract's error codes (api-contract §13 and Additions). Every limit is checked before any work:
text over 4,000 characters is 422 `too_long`, a file over 5 MB is 413 `file_too_large`, anything that
is not a PDF is 415 `unsupported_file`. One shock runs at a time in this process (409
`shock_in_progress`, with its `shock_id`), none starts during a full run (409 `run_in_progress`), and the
same content again returns the earlier `shock_id` with "Already counted".

Only the live path spends paid AI calls, so only it is limited (`app.services.spend_guard`): per client IP
per hour, per IST day, and under the daily ₹ cap (429 `shock_rate_limited` / `daily_spend_cap`). The
"Already counted" answer and recorded replays are free and never limited; a preset that hits a limit
plays its recording instead (with the replay banner).

Saved evidence is chosen here and only for presets; free-form input is always checked live.
"""

from __future__ import annotations

import asyncio
import secrets
import tempfile
import threading
from collections.abc import AsyncIterator, Coroutine
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

from app.api.sse import sse_frames
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.events import EventBus, bus
from app.data import universe
from app.domain.models import FeedItem, FileInfo
from app.feed import evidence
from app.feed.evidence import Gatherer
from app.feed.ingest import MAX_CLAIMED_SOURCE_CHARS, RawItem
from app.guardrails import injection_scanner as scanner
from app.guardrails.trust_ladder import Claim, Evidence
from app.services import spend_guard
from app.shock import presets, replay, store
from app.shock.models import ALREADY_COUNTED, ShockView, Submitted
from app.shock.runner import run_shock
from app.shock.steps import CHECKING_REASON, ShockContext
from app.store.db import session

MAX_TEXT_CHARS = 4_000  # api-contract §13
MAX_URL_CHARS = 2_000
MAX_FILE_BYTES = scanner.MAX_PDF_BYTES  # 5 MB
MAX_FILE_NAME_CHARS = 120
TITLE_CHARS = 200
CHUNK_BYTES = 64 * 1024
PDF_TYPES = frozenset({"application/pdf", "application/x-pdf"})
PDF_MAGIC = b"%PDF-"
REPLAY_SPEED = 1.0  # recorded timings as they were; tests speed it up
SSE_PING_S = 10.0  # spec 11 §5: keeps Render's proxy from closing a quiet stream


class Upload(Protocol):
    """What the router hands over for a file field (FastAPI's UploadFile fits)."""

    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...


@dataclass(frozen=True)
class ShockInput:
    """The POST form, untrusted. At least one of text, url, file or preset."""

    text: str | None = None
    url: str | None = None
    claimed_source: str | None = None
    preset: str | None = None
    file: Upload | None = None


class ShockBusyError(ApiError):
    """409 `shock_in_progress`: another shock is running. Carries its id so the client can follow it."""

    def __init__(self, shock_id: str) -> None:
        super().__init__(409, "shock_in_progress", "Another item is being checked. Follow that one, or try again soon.")
        self.shock_id = shock_id


_lock = threading.Lock()  # one shock at a time, process-wide
_active: str | None = None
_tasks: set[asyncio.Task[None]] = set()  # strong references so running shocks are not garbage-collected
_replays: dict[str, ShockView] = {}  # replays write nothing to the database, so their results live here


# ---------- input ----------


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _safe_file_name(name: str | None) -> str:
    """A display name only: the last path part, printable, short. It is never used as a path."""
    base = (name or "upload.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    shown = "".join(ch for ch in base if ch.isprintable()).strip() or "upload.pdf"
    return shown[:MAX_FILE_NAME_CHARS]


async def read_pdf(upload: Upload) -> tuple[str, bytes]:
    """Stream the upload to a temp file with a hard 5 MB cap, then check its type and magic bytes."""
    if (upload.content_type or "").split(";")[0].strip().lower() not in PDF_TYPES:
        raise ApiError(415, "unsupported_file", "Only PDF files can be checked.")
    with tempfile.TemporaryFile() as tmp:
        size = 0
        while chunk := await upload.read(CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ApiError(413, "file_too_large", "The file is too large (limit 5 MB).")
            tmp.write(chunk)
        tmp.seek(0)
        data = tmp.read()
    if not data.startswith(PDF_MAGIC):
        raise ApiError(415, "unsupported_file", "This file is not a PDF, so it cannot be checked.")
    return _safe_file_name(upload.filename), data


def _check_url(url: str) -> str:
    parts = urlsplit(url)
    if len(url) > MAX_URL_CHARS or parts.scheme not in ("http", "https") or not parts.hostname:
        raise ApiError(422, "bad_url", "Give a full web link that starts with http:// or https://.")
    return url


def _split_text(text: str) -> tuple[str, str]:
    """Title and body from pasted text, so the two together read as the text once (never twice)."""
    first, _, rest = text.partition("\n")
    first = first.strip()
    if len(first) <= TITLE_CHARS:
        return first, rest.strip()
    cut = first.rfind(" ", 0, TITLE_CHARS)
    cut = cut if cut > 0 else TITLE_CHARS
    return first[:cut], (first[cut:].strip() + ("\n" + rest.strip() if rest.strip() else "")).strip()


async def build_raw(form: ShockInput, received_at: datetime) -> tuple[RawItem, presets.Preset | None]:
    """The raw item from the form, every limit checked before any work. Presets load their bundled sample."""
    text, url, source = _clean(form.text), _clean(form.url), _clean(form.claimed_source)
    if text and len(text) > MAX_TEXT_CHARS:
        raise ApiError(422, "too_long", f"The text is too long (limit {MAX_TEXT_CHARS:,} characters).")
    if source and len(source) > MAX_CLAIMED_SOURCE_CHARS:
        raise ApiError(422, "too_long", f"The source name is too long (limit {MAX_CLAIMED_SOURCE_CHARS} characters).")
    pdf = await read_pdf(form.file) if form.file is not None else None
    preset_name = _clean(form.preset)
    if preset_name and not (text or url or pdf):
        try:
            preset = presets.load(preset_name, received_at)
        except KeyError as exc:
            raise ApiError(422, "unknown_preset", f"Unknown sample. Use one of: {', '.join(presets.PRESETS)}.") from exc
        return preset.raw, preset
    if not (text or url or pdf):
        raise ApiError(422, "empty_item", "Paste some text, add a link or attach a PDF.")
    url = _check_url(url) if url else None
    if pdf is not None:
        name, data = pdf
        raw = RawItem(
            origin="user", title=name, file_name=name, pdf=data, url=url, claimed_source=source, received_at=received_at
        )
    else:
        title, body = _split_text(text) if text else (url or "", "")
        raw = RawItem(origin="user", title=title, body=body, url=url, claimed_source=source, received_at=received_at)
    return raw, None


def _first_item(raw: RawItem) -> FeedItem:
    """The feed row as written at `received`: untrusted until scan and verify say otherwise."""
    return FeedItem(
        id="",
        received_at=raw.received_at.astimezone(universe.IST).isoformat(),
        origin=raw.origin,
        title=raw.title,
        body_preview="",
        claimed_source=raw.claimed_source,
        url=raw.url,
        file_name=raw.file_name,
        trust="unverified",
        trust_reason=CHECKING_REASON,
        file=FileInfo(pages=0, bytes=len(raw.pdf)) if raw.pdf is not None else None,
    )


def _live_gatherer() -> Gatherer:
    mirrors = get_settings().official_mirror_hosts

    def gather(claim: Claim) -> Evidence:
        return evidence.live_evidence(claim, mirror_hosts=mirrors)

    return gather


def _saved_gatherer(copies: Evidence) -> Gatherer:
    def gather(_claim: Claim) -> Evidence:
        return copies

    return gather


# ---------- submit ----------


def _replay_wanted(preset: presets.Preset | None) -> bool:
    """Replay only when switched on, for a preset, and the model provider cannot be reached (no key)."""
    return preset is not None and get_settings().shock_replay and not get_settings().llm.api_key_set


def _start(coro: Coroutine[Any, Any, None]) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _replay(shock_id: str, events: list[replay.Recorded], final: ShockView) -> None:
    try:
        await replay.play(shock_id, events, channel=bus, speed=REPLAY_SPEED)
    finally:
        _replays[shock_id] = final


async def _run(ctx: ShockContext) -> None:
    global _active
    try:
        await run_shock(ctx)
    finally:
        with _lock:
            _active = None


def _start_replay(preset: presets.Preset) -> Submitted:
    try:
        events = replay.recording(preset.name)
    except KeyError as exc:
        raise ApiError(503, "llm_unavailable", "The AI model cannot be reached, and there is no recording.") from exc
    done = [e for e in events if e.event == "done"]
    if not done:
        raise ApiError(503, "llm_unavailable", "The AI model cannot be reached, and the recording is incomplete.")
    shock_id = f"shk_replay_{secrets.token_hex(4)}"
    final = replay.relabel(done[-1].data, shock_id)
    _replays[shock_id] = final.model_copy(update={"status": "running"})
    _start(_replay(shock_id, events, final))
    return Submitted(shock_id=shock_id)


def _guard_live(client_ip: str, preset: presets.Preset | None) -> Submitted | None:
    """None when a live check may start (and counts it); a replay when a limited preset has a recording."""
    try:
        spend_guard.check_shock_live(client_ip)
    except ApiError as limited:
        if preset is None:
            raise
        try:
            return _start_replay(preset)
        except ApiError:
            raise limited from None
    spend_guard.record_shock_live(client_ip)
    return None


async def submit(form: ShockInput, now: datetime | None = None, *, client_ip: str = "unknown") -> tuple[Submitted, int]:
    """Accept one item and start its check. Returns the body and status (202 new, 200 already counted)."""
    global _active
    received_at = (now or universe.now_ist()).replace(microsecond=0)
    raw, preset = await build_raw(form, received_at)
    if _replay_wanted(preset) and preset is not None:
        return _start_replay(preset), 202
    sha = raw.sha256()
    with _lock:
        with session() as conn:
            earlier = store.find_by_sha(conn, sha)
            if earlier is not None:
                row = store.get(conn, earlier)
                return Submitted(shock_id=earlier, feed_id=row.feed_id if row else None, note=ALREADY_COUNTED), 200
            if _active is not None:
                raise ShockBusyError(_active)
            if store.full_run_active(conn):
                raise ApiError(409, "run_in_progress", "A full re-run is writing forecasts. Try again when it ends.")
        played = _guard_live(client_ip, preset)
        if played is not None:
            return played, 202
        with session() as conn:
            opened = store.open_shock(conn, _first_item(raw), sha, received_at)
            row = store.get(conn, opened.shock_id)
        _active = opened.shock_id
    item = row.item if row and row.item else _first_item(raw)
    gather = _saved_gatherer(preset.evidence) if preset and preset.evidence else (None if preset else _live_gatherer())
    ctx = ShockContext(
        shock_id=opened.shock_id,
        feed_id=opened.feed_id,
        run_id=opened.run_id,
        raw=raw,
        sha256=sha,
        item=item,
        gather=gather,
        sample=preset is not None,
        events=bus,
    )
    _start(_run(ctx))
    return Submitted(shock_id=opened.shock_id, feed_id=opened.feed_id), 202


def active_shock() -> str | None:
    """The id of the shock running now, if any."""
    return _active


# ---------- reading ----------


def _unknown() -> ApiError:
    return ApiError(404, "unknown_shock", "We have no check with that id.")


def get_result(shock_id: str) -> ShockView:
    """The result once done; while running, `status: "running"` with the item so far (api-contract Additions)."""
    if shock_id in _replays:
        return _replays[shock_id]
    with session() as conn:
        row = store.get(conn, shock_id)
    if row is None or row.item is None:
        raise _unknown()
    if row.result is not None:
        return row.result
    return ShockView(id=row.id, status="running", outcome="held", item=row.item)


async def _with_ids(frames: AsyncIterator[str]) -> AsyncIterator[str]:
    """Number each event frame (`id: n`), so a reconnecting client can drop what it already has."""
    n = 0
    async for frame in frames:
        if frame.startswith(":"):
            yield frame
            continue
        n += 1
        yield f"id: {n}\n{frame}"


def event_frames(shock_id: str) -> AsyncIterator[str]:
    """SSE frames for one shock: everything so far, then live events until `done`.

    A shock from before a restart is replayed from `shocks.events_json`.
    """
    if shock_id == _active or shock_id in _replays or bus.history(shock_id) or bus.is_closed(shock_id):
        return _with_ids(sse_frames(shock_id, bus, SSE_PING_S))
    with session() as conn:
        row = store.get(conn, shock_id)
    if row is None:
        raise _unknown()
    stored = EventBus()
    for event in row.events:
        stored.emit(shock_id, event.event, event.data)
    stored.close(shock_id)
    return _with_ids(sse_frames(shock_id, stored, SSE_PING_S))


def reset() -> None:
    """Forget the running shock, replays and per-IP limits (tests only; a real process never needs it)."""
    global _active
    with _lock:
        _active = None
    _replays.clear()
    spend_guard.reset()
