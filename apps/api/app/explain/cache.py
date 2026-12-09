"""Explain-card storage and the Hindi background jobs (design/dost/logic/explain-i18n-voice.md §2).

A card is fixed per `(forecast_id, version, lang)`. It is stored in the `kv` table under a hashed key,
so a shock's new version can never be answered with the old version's card, and a request can never
steer the key (the key is a sha256 of validated values, not text from the request).

Hindi takes three model calls, so it is generated in the background: while a job runs the API answers
202 `explain_pending`. `Jobs` holds the running tasks and the last failure per key; a failure is
reported once, then the next request may try again.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from collections.abc import Awaitable, Callable

from app.core.errors import ApiError
from app.domain.models import Explain, Lang

KEY_PREFIX = "explain:"


def key_for(forecast_id: str, version: int, lang: Lang) -> str:
    """The kv key for one card: `explain:` + sha256 of the forecast id, version and language."""
    digest = hashlib.sha256(f"{forecast_id}\n{version}\n{lang}".encode()).hexdigest()
    return KEY_PREFIX + digest


def get(conn: sqlite3.Connection, key: str) -> Explain | None:
    """The stored card for `key`, or None (also None if it no longer fits the contract model)."""
    row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    try:
        return Explain.model_validate_json(row[0])
    except ValueError:
        return None


def put(conn: sqlite3.Connection, key: str, card: Explain) -> None:
    """Store `card` under `key` (replacing any older value). Does not commit."""
    conn.execute(
        "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, card.model_dump_json()),
    )


class Jobs:
    """Background generation tasks per cache key, and the error each failed one left behind."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._errors: dict[str, ApiError] = {}

    def running(self, key: str) -> bool:
        """True while a job for `key` has not finished."""
        task = self._tasks.get(key)
        return task is not None and not task.done()

    def start(self, key: str, work: Callable[[], Awaitable[None]]) -> asyncio.Task[None]:
        """Run `work()` in the background for `key` (a no-op returning the same task if one is running)."""
        if self.running(key):
            return self._tasks[key]

        async def run() -> None:
            try:
                await work()
            except ApiError as exc:
                self._errors[key] = exc
            except Exception:  # any other failure still surfaces as a clean API error, never a silent lost task
                self._errors[key] = ApiError(503, "llm_unavailable", "The Hindi card could not be written just now.")
            finally:
                self._tasks.pop(key, None)

        task = asyncio.get_running_loop().create_task(run())
        self._tasks[key] = task
        return task

    async def drain(self) -> None:
        """Wait for every running job to finish (tests, and a clean shutdown)."""
        await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    def take_error(self, key: str) -> ApiError | None:
        """The error the last job for `key` ended with, cleared so a later request can retry."""
        return self._errors.pop(key, None)

    def reset(self) -> None:
        """Forget every job and error (tests)."""
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()
        self._errors.clear()


jobs = Jobs()
