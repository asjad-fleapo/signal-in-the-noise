# 0006: Every model call goes through the Mesh API gateway

**Status:** Accepted

**Context.** The agents need two model tiers (a strong one for the Judge and Skeptic, a cheap one for everything else), and one budget we can see in rupees. Holding separate Anthropic and OpenAI accounts means separate keys, spend caps and invoices. The Mesh API (meshapi.ai) is one OpenAI-compatible gateway in front of every major model, with one key, a spend cap and a public model catalog with prices.

**Decision.** `LLM_PROVIDER=mesh` is the default. `MeshProvider` is the existing OpenAI path pointed at `MESH_BASE_URL` (default `https://api.meshapi.ai/v1`) with `MESH_API_KEY`; it adds no dependency. Tier defaults are `openai/gpt-4.1-mini` (strong, $0.40 / $1.60 per 1M tokens) and `openai/gpt-4.1-nano` (cheap, $0.10 / $0.40), both listed with `supports_structured_output: true` in `GET /v1/public/models` on 2026-12-09. The Mesh budget is small, so the defaults are low-cost, non-reasoning models: reasoning models (gpt-5-nano/mini) bill their hidden reasoning tokens as output. `RUN_BUDGET_INR` defaults to ₹100, and the key should carry a per-key spend cap in the Mesh dashboard. Claude models stay one `LLM_MODEL` change away. The Anthropic and OpenAI providers stay, so ADR 0004's env-only switch still holds.

**Consequences.**
- Mesh returns no cost in the response. `app/llm/cost.py` prices tokens from the catalog prices pinned there; re-check them before a full run.
- A response from the gateway's own cache (`X-Cache: HIT`) is not billed, so its `llm_calls` row costs ₹0.
- Not every model enforces `response_format`; some reply in prose. The wrapper's own JSON validation and one repair retry stay in place.
- The gateway already retries 408, 429 and 5xx, so the SDK's retries are off. Mesh error codes map to `llm_unavailable` / `llm_timeout` with clear messages (spend limit, bad key, unknown model).
- The key stays server-side: it is read from the environment, never logged or returned, and `render.yaml` marks it `sync: false`.
