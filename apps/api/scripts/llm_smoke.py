"""One tiny live call through `app.llm.call` to prove the configured provider works (issue #40).

Run from apps/api (it spends a fraction of a rupee; it is not part of the test suite):

    ../../scripts/py scripts/llm_smoke.py                     # reads apps/api/.env
    ../../scripts/py scripts/llm_smoke.py --tier strong --env-file /path/to/.env

It prints the provider, model, tokens and ₹ cost from the `llm_calls` row, never the API key. The
call writes to a throwaway SQLite file, so the app's database is untouched.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

API_ROOT = Path(__file__).resolve().parents[1]  # apps/api
if str(API_ROOT) not in sys.path:  # run as a plain script: make `app` importable
    sys.path.insert(0, str(API_ROOT))

from app import llm  # noqa: E402 - needs the sys.path entry above
from app.core.config import get_settings  # noqa: E402
from app.store.db import init_db  # noqa: E402

SYSTEM = "You are a terse test responder. Reply with JSON only, matching the schema."
RUN_ID = "llm-smoke"

log = logging.getLogger("scripts.llm_smoke")


class SmokeAnswer(BaseModel):
    """The structured answer the smoke call asks for."""

    capital: str = Field(max_length=40)
    confidence_pct: int = Field(ge=0, le=100)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """`--tier cheap|strong` and `--env-file` (default apps/api/.env)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tier", choices=["cheap", "strong"], default="cheap")
    parser.add_argument("--env-file", type=Path, default=API_ROOT / ".env")
    return parser.parse_args(argv)


async def smoke(tier: llm.Tier) -> SmokeAnswer:
    """One structured call. A nonce in the user turn keeps it out of the gateway's response cache."""
    user = f"What is the capital of India? (nonce {time.time_ns()})"
    return await llm.call("smoke", tier, SYSTEM, user, SmokeAnswer, run_id=RUN_ID, max_tokens=200)


def main(argv: list[str] | None = None) -> int:
    """Run the call and report what it cost. Exit 1 with the contract error message if it fails."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.env_file.is_file():
        load_dotenv(args.env_file, override=False)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["DB_PATH"] = str(Path(tmp) / "smoke.db")
        get_settings.cache_clear()
        init_db()
        cfg = get_settings().llm
        log.info("provider: %s  key set: %s  (%s)", cfg.provider, cfg.api_key_set, cfg.key_env)
        try:
            answer = asyncio.run(smoke(args.tier))
        except (llm.LLMUnavailable, llm.LLMTimeout, llm.StageFailed) as exc:
            log.info("FAILED: %s: %s", type(exc).__name__, getattr(exc, "detail", exc))
            return 1
        cost = llm.cost_for(RUN_ID)
        model = cfg.model if args.tier == "strong" else cfg.model_cheap
        log.info("model: %s  tier: %s", model, args.tier)
        log.info("answer: %s", answer.model_dump())
        log.info("tokens: in %d, out %d  cache hit: %s%%", cost.input_tokens, cost.output_tokens, cost.cache_hit_pct)
        log.info("cost: ₹%.4f ($%.6f)  time: %ss", cost.inr, cost.usd, cost.seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
