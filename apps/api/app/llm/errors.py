"""Errors raised by the LLM path.

`LLMUnavailable` and `LLMTimeout` are `ApiError`s, so a router that lets them through answers with the
contract codes `llm_unavailable` (503) and `llm_timeout` (504). `StageFailed` is for the pipeline: the
model answered, but twice without a usable structured output, so that stage is marked failed.
"""

from __future__ import annotations

from app.core.errors import ApiError


class LLMUnavailable(ApiError):  # noqa: N818 - contract names (issue #1, api-contract.md)
    """The provider could not be reached, rejected the request, or no API key is set."""

    def __init__(self, detail: str = "The AI model is not available right now. Please try again in a minute."):
        super().__init__(503, "llm_unavailable", detail)


class LLMTimeout(ApiError):  # noqa: N818 - contract names (issue #1, api-contract.md)
    """The provider did not answer within the time limit."""

    def __init__(self, detail: str = "The AI model took too long to answer. Please try again."):
        super().__init__(504, "llm_timeout", detail)


class StageFailed(Exception):  # noqa: N818 - the pipeline stage status it maps to
    """Two attempts in a row gave no valid output (bad JSON, schema mismatch, refusal or cut off)."""

    def __init__(self, agent: str, reason: str):
        super().__init__(f"{agent}: {reason}")
        self.agent = agent
        self.reason = reason
