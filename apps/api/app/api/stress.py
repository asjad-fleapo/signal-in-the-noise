"""GET and POST /api/portfolio/stress: What-if stress tests on the paper book (contract §19).

A what-if is a made-up bad day, not a forecast, and nothing here trades. Every shock input is
bounded (portfolio-and-risk.md §7), unknown fields and sector names are rejected, and an all-zero
scenario is refused, each with 422.
"""

from __future__ import annotations

from typing import Self

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data import universe
from app.domain.models import StressResult
from app.portfolio.stress import Shocks
from app.services.stress import StressReport, custom, preset_report

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])

LABEL_MAX = 80


class ShocksIn(BaseModel):
    """The scenario terms. `usdinr_pct` is the % rise in USD/INR: a weaker rupee is positive."""

    model_config = ConfigDict(extra="forbid")

    nifty_pct: float = Field(default=0, ge=-30, le=30, allow_inf_nan=False)
    repo_bps: float = Field(default=0, ge=-200, le=200, allow_inf_nan=False)
    usdinr_pct: float = Field(default=0, ge=-20, le=20, allow_inf_nan=False)
    sector: dict[str, float] = Field(default_factory=dict, max_length=len(universe.SECTORS))

    @field_validator("sector")
    @classmethod
    def known_sectors_in_range(cls, value: dict[str, float]) -> dict[str, float]:
        for name, move in value.items():
            if name not in universe.SECTORS:
                raise ValueError(f"unknown sector {name[:40]!r}; use one of: {', '.join(universe.SECTORS)}")
            if not -50 <= move <= 50:
                raise ValueError(f"the {name} move must be between -50 and 50 percent")
        return {name: move for name, move in value.items() if move != 0}

    def to_shocks(self) -> Shocks:
        return Shocks(self.nifty_pct, self.repo_bps, self.usdinr_pct, dict(self.sector))


class StressIn(BaseModel):
    """POST body: an optional plain label and the shocks; at least one shock must be non-zero."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str | None = Field(default=None, max_length=LABEL_MAX)
    shocks: ShocksIn

    @field_validator("label")
    @classmethod
    def plain_label(cls, value: str | None) -> str | None:
        if value is not None and any(not ch.isprintable() or ch in "<>" for ch in value):
            raise ValueError("the label must be plain text")
        return value or None

    @model_validator(mode="after")
    def not_all_zero(self) -> Self:
        if self.shocks.to_shocks().is_empty():
            raise ValueError("move at least one shock away from zero")
        return self


@router.get("/stress", response_model=StressReport)
def stress_presets() -> StressReport:
    """The four preset what-ifs on the current paper book."""
    return preset_report()


@router.post("/stress", response_model=StressResult)
def stress_custom(body: StressIn) -> StressResult:
    """One custom what-if on the current paper book; 422 on an out-of-range or all-zero scenario."""
    return custom(body.shocks.to_shocks(), body.label)
